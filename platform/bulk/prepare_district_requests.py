#!/usr/bin/env python3
"""One quote-first Public Information Act letter per groundwater authority
whose permit register and reported production this project could not read
from a published record — filled from the stores and tracked for readiness →
records_requests/water/districts/<slug>.txt and
data/water/district_request_queue.json. This sends nothing. A letter the send
logs record as sent (oil_set_reply_log.csv, frac24_reply_log.csv) is marked
so, in the queue and in its own header, with the copy as sent and the reply's
due date (round 7, step 64), so no store contradicts what went.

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
THE FRAC-WATER QUESTION. Every district whose rules, as read by hand into its
oilfield: block in district_rules.yaml, are SILENT on a well supplying water for
hydraulic fracturing is asked for its existing records on such a well
(oilfield_questions in the queue). A district that already gets a permit-register
letter is asked inside that letter, as item 3, so no district is written to twice;
the rest get a short letter of their own from district_oilfield_question_TEMPLATE.txt.
A permit-register letter that went before the district's rules were read, and
whose text as sent does not carry the question, is not given it: the draft of a
sent letter never gains a question the letter did not ask. The question gets a
short letter of its own, NOT SENT, which says that the earlier letter went
without it; whether a second letter goes to the district is a person's decision.

Nothing here sends, accepts a fee or enters an agreement. Requester name and
address are placeholders in the drafts. No officer's name or address is stored.
"""
from __future__ import annotations

import csv
import datetime as _dt
import gzip
import json
import os
import re
import sys
import textwrap

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
W = os.path.join(ROOT, "data", "water")
LOCATOR = os.path.join(W, "district_permit_registers.json")
DIRECTORY = os.path.join(W, "gcd_directory.json")
PRODUCTION = os.path.join(W, "district_production.json")
LEVELS = os.path.join(W, "district_water_levels.json")
SUBS_WELLS = os.path.join(W, "subsidence_wells.json")
TEMPLATE = os.path.join(ROOT, "records_requests", "water", "district_permit_register_request_TEMPLATE.txt")
OILFIELD_TEMPLATE = os.path.join(ROOT, "records_requests", "water", "district_oilfield_question_TEMPLATE.txt")
RULES = os.path.join(W, "district_rules.yaml")
# A district whose rulebook could not be read as adopted law, or that publishes none, is asked for it inside its
# permit-register letter.
RULES_ASKS = {
    "Duval County Groundwater Conservation District": {
        "ask": ("THE DISTRICT'S RULES AS ADOPTED: a complete copy of the District's rules as amended by the Board on July 29, "
                "2026, showing the effective date of those amendments, or the board order or resolution adopting them that "
                "states the effective date. The file the District's website posts as its 2026 rules leaves the effective "
                "date blank and ends at printed page 75, partway through Rule 11, before the Rules 12 to 14 its own table "
                "of contents lists."),
        "why": ("the file the District posts for 2026 (http://www.duvalgcd.com/docs/2026ProposedRules.pdf, read 2026-10-29) is "
                "named Proposed, leaves the effective date blank ('August __, 2026') beside a revision record dated July 29, "
                "2026, and ends at printed page 75, before Rule 13 on water wells associated with oil, gas and mining "
                "activities; the rules held are the 2018 text, which predates the 2025 and 2026 amendments"),
        "read_on": "2026-10-29"},
    # 2026-11-06, the district boundary refresh: HB 5320 (2025) dissolved Starr County GCD, whose rules are the ones held,
    # and its successor publishes none under its own name (platform/docs/oilfield-water.md, "The district boundaries from
    # TCEQ"). Records, never a question: the rules it applies, or the board's record of continuing the old ones.
    "Starr County Drainage and Groundwater Conservation District": {
        "ask": ("THE DISTRICT'S RULES: a complete copy of the rules the District applies to water wells as a groundwater "
                "conservation district, showing the date they were adopted or took effect; or, if the District applies the "
                "rules of the dissolved Starr County Groundwater Conservation District (most recently amended effective "
                "December 17, 2020), the board order, resolution or notice by which it adopted or continued them. No rules "
                "under the District's own name are published that this request could find."),
        "why": ("HB 5320 (89th Legislature, effective September 1, 2025) dissolved the Starr County Groundwater Conservation "
                "District and transferred its assets, liabilities, contracts and records to this District, and says nothing "
                "of its rules; TWDB's directory lists no website for this District and no management plan newer than the "
                "dissolved district's of 2021, and a web search on 2026-11-06 found only the statute; the rules held are the "
                "dissolved district's, as amended effective December 17, 2020, read 2026-09-17, and are not read as this "
                "District's"),
        "read_on": "2026-11-06"},
}
NUMBER_WORDS = {2: "two", 3: "three", 4: "four"}
# Records, never a question: the Public Information Act reaches records that exist and does not require a district to
# answer a question or create information (round-2 review, 2026-10-30), so the ask names the kinds of record that would
# govern such a well and leaves the reading of them to us.
FRAC_ASK = ("the District's existing records that govern a water well supplying water for the hydraulic fracturing of an "
            "oil or gas well: any rule, board order or resolution, written policy or guidance, notice, or permit or "
            "registration form that applies to such a well, including any such record that applies, or declines to "
            "apply, the exemption in Water Code § 36.117(b)(2) for a well supplying a rig drilling an oil or gas well")
OUT_DIR = os.path.join(ROOT, "records_requests", "water", "districts")
OUT = os.path.join(W, "district_request_queue.json")
REQ = os.path.join(ROOT, "records_requests", "water")
SEND_LOGS = (os.path.join(REQ, "oil_set_reply_log.csv"), os.path.join(REQ, "frac24_reply_log.csv"),   # round 7, step 64
             os.path.join(REQ, "registers_reply_log.csv"))   # round 10, step 88: a row counts once its sent date is filled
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


def frac_silent() -> dict:
    """{the directory's name for the district: (its rules key, its oilfield block)} for every district whose rules, as read
    by hand, are SILENT on a well supplying water for hydraulic fracturing. SILENT is not NO: these are the districts the
    question is worth asking."""
    if not os.path.exists(RULES):
        return {}
    import yaml
    with open(RULES, encoding="utf-8") as fh:
        rules = (yaml.safe_load(fh) or {}).get("districts") or {}
    names = {x.get("rules_key"): x["name"] for x in _load(DIRECTORY).get("districts", []) if x.get("rules_key")}
    out = {}
    for key, v in rules.items():
        o = v.get("oilfield") if isinstance(v, dict) else None
        if isinstance(o, dict) and str((o.get("frac_supply_requires_permit") or {}).get("value") or "").upper() == "SILENT":
            out[names.get(key, key)] = (key, o)
    return out


def _rules_read(o: dict) -> str:
    return f"{o.get('read_from') or 'the District rules'}, read by hand {o.get('read_on') or 'undated'}"


def _frac_ask(o: dict) -> str:
    """The frac-water item of a permit-register letter, for a district whose rules are silent on it."""
    return (f"WATER FOR HYDRAULIC FRACTURING: {FRAC_ASK}. The District's rules ({_rules_read(o)}) were read and no "
            "provision on such a well was found; if no such record exists, saying so is a complete answer.")


FRAC_MARK = "WATER FOR HYDRAULIC FRACTURING"


def went_without(s: dict | None, mark: str = FRAC_MARK) -> bool:
    """True where the send logs record a letter as sent and its text as sent does not carry `mark`. A sent letter whose
    copy as sent is not on record counts as having gone without it: nothing shows that it asked."""
    if not s:
        return False
    p = os.path.join(ROOT, s["sent_copy"]) if s.get("sent_copy") else None
    if not p or not os.path.exists(p):
        return True
    with open(p, encoding="utf-8") as fh:
        return mark not in " ".join(fh.read().split())


def _item(n: int, text: str) -> str:
    return textwrap.fill(f"{n}. {text}", width=79, initial_indent="  ", subsequent_indent="     ")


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


def letter(name: str, rec: dict, d: dict, held: dict, ready: tuple[str, str], template: str, frac: dict | None = None,
           rules_ask: dict | None = None) -> str:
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
             f"Counties the District's mapped boundary covers (TCEQ's district layer, a county counted where the overlap is at "
             f"least 0.5% of the District's area, or 5 km2 where its enabling law or TCEQ's own county count leaves room for "
             f"the county; not the District's own statement): "
             f"{', '.join(counties) or '(none mapped)'}",
             f"Website on record: {site}",
             f"Locator finding: {rec['finding']} (read {rec.get('read_on')}); pages read: {', '.join(pages) if pages else 'none'}"]
    if held.get("held"):
        lines.append(f"Already held, NOT asked for: {held['held']}")
    if held.get("ask"):
        lines.append(f"The ask, narrowed: {held['ask']}")
    extras = []
    if frac:
        extras.append((_frac_ask(frac), "the District's records on a well supplying water for hydraulic fracturing — its rules "
                       f"({_rules_read(frac)}) are SILENT on such a well (the oilfield: block in data/water/district_rules.yaml)"))
    if rules_ask:
        extras.append((rules_ask["ask"], f"the District's rules as adopted, with their effective date — {rules_ask['why']}"))
    for n, (_text, why) in enumerate(extras, start=3):
        lines.append(f"Also asked, as item {n}: {why}")
    lines += ["Fields asked: use class, county, aquifer or formation, permitted annual volume and unit, status, term or expiration; reported production by year with unit",
              "Periods asked: the current register; the most recent five reporting years of production",
              "Formats accepted: the District's existing export (database export, CSV, XLSX, delimited text); a scan if paper; a link if published",
              "Reason stated in the letter: to state, for land in the District, how much is already permitted and how much was produced, kept apart; holders are not the object",
              "Retention on receipt: platform/bulk/import_district_permit_register.py keeps counts, sums and a size distribution by use, county and aquifer; holder name, permit number and per-permit volume are dropped at the row",
              "Charges: an itemised estimate is asked for first (§ 552.2615); nothing is owed on sending; nothing has been sent",
              "-----------------------------------------------------------", ""]
    body = body.replace("\n---\n", "\n" + "\n".join(lines) + "\n---\n", 1)
    if extras:
        anchor = "     the unit and the reporting year.\n"
        assert body.count(anchor) == 1
        body = body.replace(anchor, anchor + "".join("\n" + _item(n, text) + "\n" for n, (text, _why) in enumerate(extras, start=3)), 1)
        body = (body.replace("electronic copies of two existing records", f"copies of {NUMBER_WORDS[2 + len(extras)]} existing records", 1)
                .replace("If either record", "If any of these records", 1)
                .replace("\neither record on its website", "\nany of these records on its website", 1))
        paras = body.split("\n\n")
        for i, para in enumerate(paras):
            if para.startswith("I am requesting EXISTING RECORDS.") or para.startswith("Under the Texas Public Information Act"):
                paras[i] = textwrap.fill(" ".join(para.split()), width=79)
        body = "\n\n".join(paras)
    if held.get("held") or held.get("ask"):
        # Narrow the numbered asks inside the letter itself.
        note = ("\nWHAT THIS REQUEST DOES NOT COVER. The following is already published by the District and has been read; no copy is needed: "
                f"{held.get('held')}. This request is for the remainder: {held.get('ask')}.\n")
        body = body.replace("\nI am requesting EXISTING RECORDS.", note + "\nI am requesting EXISTING RECORDS.", 1)
    return body


def oilfield_letter(name: str, key: str, o: dict, rec: dict, d: dict, template: str, after: dict | None = None) -> str:
    """The short letter for a district whose rules are silent on frac water and who gets no permit-register letter,
    or whose permit-register letter went without the question (`after`: that letter, its sent date, its copy as sent)."""
    site = rec.get("website") or d.get("website") or "(none on record)"
    contact = (f"the District's website ({site}), its TWDB directory entry ({d.get('twdb_page')}) and TCEQ's GCD contact list\n"
               f"          ({d.get('contact_list') or TCEQ_CONTACTS}) — a person confirms the officer and address from those before sending;\n"
               f"          this project stores no officer's name or address")
    body = template.replace("{DISTRICT NAME}", name)
    body = body.replace("{from the district's own website — the locator store records the site read;\n          this project stores no officer's name or address}", contact)
    # The two paragraphs that take a filled-in value are re-wrapped; the rest stay as the template sets them.
    paras = body.split("\n\n")
    for i, para in enumerate(paras):
        if "{FRAC ASK}" in para or "{RULES READ}" in para:
            para = para.replace("{FRAC ASK}", FRAC_ASK).replace("{RULES READ}", _rules_read(o))
            paras[i] = textwrap.fill(" ".join(para.split()), width=79)
    body = "\n\n".join(paras)
    if after:
        old = ("A district that already has a\npermit-register letter is asked this inside that letter instead, so no\n"
               "district is written to twice.")
        assert body.count(old) == 1, "the template's header has moved"
        new = (f"This District's\npermit-register letter went on {after['sent']}, before its rules were read, and\n"
               "did not carry this question: this is a second letter to the District.")
        body = body.replace(old, new, 1)
        opening = "To the Public Information Officer:\n\n"
        assert body.count(opening) == 1, "the template's opening has moved"
        body = body.replace(opening, opening + textwrap.fill(
            f"This request is separate from the one sent to the District on {after['sent']} for its permit register "
            "and reported production, and it asks for different records.", width=79) + "\n\n", 1)
    lines = ["", "--- PREPARED FOR THIS DISTRICT (not part of the letter) ---",
             "Status: DRAFT — NOT SENT; a person reviews it and decides whether to send",
             f"Why this district: its rules ({_rules_read(o)}) are SILENT on a well supplying water for hydraulic fracturing "
             f"(the oilfield: block under '{key}' in data/water/district_rules.yaml)",
             f"Rules read from: {o.get('source_url') or '(no address recorded)'}",
             f"Website on record: {site}",
             (f"Permit-register letter: {after['letter']}, sent {after['sent']} without this question (the text as "
              f"sent: {after['sent_copy'] or '(no copy recorded)'}), before the District's rules were read for oilfield "
              "water; this is a second letter to the District, and whether it goes is a person's decision") if after else
             f"Locator finding: {rec.get('finding') or 'none'} — not one the permit-register letter is prepared for, so this is the only letter prepared for the District",
             "Charges: an itemised estimate is asked for first (§ 552.2615); nothing is owed on sending; nothing has been sent",
             "On receipt: the answer is read by hand into the District's oilfield: block with the record it rests on; no officer's name or address is stored",
             "-----------------------------------------------------------", ""]
    return body.replace("\n---\n", "\n" + "\n".join(lines) + "\n---\n", 1)


def sends() -> dict:
    """{letter path from the repository root: what its send log records} for each letter a log records as sent."""
    out = {}
    for p in SEND_LOGS:
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if not (r.get("sent") or "").strip():
                    continue
                m = re.search(r"text sent: (\S+?\.txt)", r.get("notes") or "")
                v = lambda k: (r.get(k) or "").strip() or None
                out[os.path.relpath(os.path.join(REQ, r["letter"]), ROOT)] = {
                    "sent": v("sent"), "reply_due": v("reply_due"), "reply_received": v("reply_received"),
                    "reply_kind": v("reply_kind"), "fee_quoted": v("fee_quoted"),
                    "sent_copy": os.path.relpath(os.path.join(REQ, m.group(1)), ROOT) if m else None,
                    "log": os.path.relpath(p, ROOT)}
    return out


def mark_sent(text: str, s: dict) -> str:
    """The draft of a letter its log records as sent says so where it said NOT SENT. The copy as sent stays the record;
    this file is still the draft, rebuilt from the stores, and may come to differ from it."""
    t = text.replace("\nPrepared by ACRE AI for submission by a person. NOT SENT.",
                     f"\nSent: {s['sent']}, at Ethan's instruction; the text as sent: {s['sent_copy'] or '(no copy recorded)'}; "
                     f"a reply is due {s['reply_due'] or '(no date recorded)'} ({s['log']})"
                     f"\nPrepared by ACRE AI for submission by a person. SENT {s['sent']}.", 1)
    t = t.replace("Status: DRAFT — NOT SENT; a person reviews it and decides whether to send",
                  f"Status: SENT {s['sent']}; this is the draft, and the text as sent is {s['sent_copy'] or '(no copy recorded)'}", 1)
    t = t.replace("; nothing is owed on sending; nothing has been sent", f"; nothing is owed on sending; sent {s['sent']}", 1)
    if "NOT SENT" in t or "nothing has been sent" in t:
        raise SystemExit("a letter the logs record as sent still says it was not: the template has moved; fix mark_sent")
    return t


def _sent_fields(s: dict | None) -> dict:
    return {"sent": s["sent"] if s else False, "reply_due": s["reply_due"] if s else None,
            "reply_received": s["reply_received"] if s else None, "sent_copy": s["sent_copy"] if s else None,
            "fee_quoted": s["fee_quoted"] if s else None, "response": s["reply_kind"] if s else None}


def build() -> dict:
    loc = _load(LOCATOR)["districts"]
    dirm = {x["name"]: x for x in _load(DIRECTORY).get("districts", [])}
    prod = set((_load(PRODUCTION).get("districts") or {}).keys())
    with open(TEMPLATE, encoding="utf-8") as fh:
        template = fh.read()
    with open(OILFIELD_TEMPLATE, encoding="utf-8") as fh:
        oil_template = fh.read()
    frac = frac_silent()
    sent = sends()
    os.makedirs(OUT_DIR, exist_ok=True)
    rows = []
    gone_without: dict = {}     # {district: the send record of a permit-register letter that went without it}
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
        slug = _slug(name)
        path = os.path.join(OUT_DIR, f"{slug}_permit_register_request.txt")
        s = sent.get(os.path.relpath(path, ROOT))
        fq = frac.get(name, (None, None))[1]
        if fq and went_without(s):
            # The letter went before the district's rules were read: its draft is not given a question it never asked.
            gone_without[name] = s
            fq = None
        text = letter(name, rec, d, held, ready, template, fq, RULES_ASKS.get(name))
        if s:
            text = mark_sent(text, s)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        rows.append({"district": name, "finding": rec["finding"], "readiness": ready[0], "why": ready[1],
                     "website": rec.get("website") or d.get("website"), "read_on": rec.get("read_on"),
                     "counties_by_boundary": (d.get("overlay") or {}).get("counties") or rec.get("counties") or [],
                     "already_held": held.get("held") or "", "ask": held.get("ask") or "the permit register and five years of reported production (the template's two records)",
                     "letter": os.path.relpath(path, ROOT), "contact_route": [rec.get("website") or d.get("website"), d.get("twdb_page"), d.get("contact_list") or TCEQ_CONTACTS],
                     **_sent_fields(s)})
    asked = {r["district"]: r for r in rows}
    rules_questions = [{"district": name, "ask": q["ask"], "why": q["why"], "read_on": q["read_on"], "letter": asked[name]["letter"],
                        "joined_to_permit_register_letter": True, "sent": asked[name]["sent"], "response": asked[name]["response"]}
                       for name, q in sorted(RULES_ASKS.items()) if name in asked]
    questions = []
    for name in sorted(frac):
        key, o = frac[name]
        joined = name in asked and name not in gone_without
        gone = gone_without.get(name)
        if joined:
            path = os.path.join(ROOT, asked[name]["letter"])
        else:
            path = os.path.join(OUT_DIR, f"{_slug(name)}_oilfield_water_question.txt")
            after = ({"letter": asked[name]["letter"], "sent": gone["sent"], "sent_copy": gone["sent_copy"]}
                     if gone else None)
            text = oilfield_letter(name, key, o, loc.get(name) or {}, dirm.get(name) or {}, oil_template, after)
            if sent.get(os.path.relpath(path, ROOT)):
                text = mark_sent(text, sent[os.path.relpath(path, ROOT)])
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        s = sent.get(os.path.relpath(path, ROOT))
        questions.append({"district": name, "rules_key": key, "question": "frac_supply_requires_permit",
                          "why": "the District's rules, read by hand, are SILENT on a well supplying water for hydraulic fracturing",
                          "rules_read_from": o.get("read_from"), "rules_read_on": o.get("read_on"), "rules_source_url": o.get("source_url"),
                          "letter": os.path.relpath(path, ROOT), "joined_to_permit_register_letter": joined,
                          **({"after_permit_register_letter_sent": gone["sent"]} if gone else {}),
                          **_sent_fields(s)})
    from collections import Counter
    by = Counter(r["readiness"] for r in rows)
    meta = {"version": "district-request-queue-1", "built": _dt.date.today().isoformat(), "requests": len(rows),
            "by_readiness": dict(sorted(by.items())), "sent": sum(1 for r in rows if r["sent"]),
            "send_logs": [os.path.relpath(p, ROOT) for p in SEND_LOGS],
            "template": os.path.relpath(TEMPLATE, ROOT), "letters": os.path.relpath(OUT_DIR, ROOT),
            "who": "the locator's REACHED_NO_PERMIT_RECORD, SITE_REFUSED, SITE_UNREACHABLE and NO_WEBSITE authorities, plus the six DATABASE_APP_ONLY "
                   "districts, each reconciled against what public services have since supplied",
            "sending": "sending, accepting a fee or entering an agreement is a person's decision, and this builder does none of them; every "
                       "letter asks for the charge estimate first and accepts a link as a complete answer; what went is what the send logs "
                       "record, each sent at Ethan's instruction, with its copy as sent",
            "retention": "no officer's name or address is stored; on receipt the aggregate-only importer keeps counts, sums and a size distribution and "
                         "drops holder name, permit number and per-permit volume at the row",
            "oilfield_questions": len(questions), "oilfield_questions_sent": sum(1 for q in questions if q["sent"]),
            "oilfield_questions_joined": sum(1 for q in questions if q["joined_to_permit_register_letter"]),
            "oilfield_questions_separate": sum(1 for q in questions if not q["joined_to_permit_register_letter"]),
            "oilfield_questions_after_a_sent_letter":
                sum(1 for q in questions if q.get("after_permit_register_letter_sent")),
            "oilfield_who": "every district whose oilfield: block in district_rules.yaml answers frac_supply_requires_permit SILENT; a "
                            "district with a permit-register letter is asked there as item 3, the rest by a short letter of their own, "
                            "so no district is written to twice, unless its permit-register letter went before its rules "
                            "were read and without the question, when the question is a second letter, prepared and not "
                            "sent; SILENT is not NO, which is why the question is asked"}
    meta["rules_questions"] = len(rules_questions)
    meta["rules_questions_sent"] = sum(1 for q in rules_questions if q["sent"])
    meta["rules_who"] = ("a district whose posted rulebook could not be read as adopted law (no effective date, or not the whole "
                         "document), or that publishes no rules under its own name (the successor HB 5320 made in Starr "
                         "County), is asked for them inside its permit-register letter")
    return {"meta": meta, "requests": rows, "oilfield_questions": questions, "rules_questions": rules_questions}


def main() -> int:
    d = build()
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
    m = d["meta"]
    print(f"{m['requests']} requests prepared, {m['sent']} sent by the logs: {m['by_readiness']}; {m['oilfield_questions']} frac-water questions "
          f"({m['oilfield_questions_joined']} inside a permit-register letter, "
          f"{m['oilfield_questions_separate']} on their own, "
          f"{m['oilfield_questions_after_a_sent_letter']} of them after a permit-register letter sent without it; "
          f"{m['oilfield_questions_sent']} sent); "
          f"letters under {m['letters']}; wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
