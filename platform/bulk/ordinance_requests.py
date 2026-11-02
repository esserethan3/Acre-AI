#!/usr/bin/env python3
"""Ordinance records requests — one written request per blocked county, and the
mailer that sends them.

The research ledger (cad_local/.research_blocked.json, gitignored) names, for
every county whose lot-size documents this environment could not reach, the
office that holds them and the one question that settles the county. This
turns that into a Texas Public Information Act request per county and sends
it from your mailbox.

    python3 platform/bulk/ordinance_requests.py --list                 # the counties, the office, the question, the address we have
    python3 platform/bulk/ordinance_requests.py --csv                  # write contacts/ordinance_requests.csv (fill in the blank emails)
    python3 platform/bulk/ordinance_requests.py --draft                # one .eml per county into contacts/outbox/ — read them first
    python3 platform/bulk/ordinance_requests.py --send                 # send every row with an address, once; contacts/ordinance_sent.json remembers
    python3 platform/bulk/ordinance_requests.py --send --county Kerr   # just one
    python3 platform/bulk/ordinance_requests.py --tceq                 # ONE request to TCEQ's Central File Room for every county's OSSF order at once

The TCEQ route: every county that runs its own OSSF program is a TCEQ
"authorized agent", and TCEQ Records Online (records.tceq.texas.gov, record
series "OCE / On-Site Sewage Facilities County General") lists a paper pocket
per county — Compliance and Correspondence, held at the Central File Room in
Austin, none of it electronic. One Public Information Act request to TCEQ for
the approved orders of all the blocked counties therefore reaches the same
documents through a single office; --tceq writes that letter (contacts/outbox/
TCEQ_central_file_room.eml) with every county in the set named in it.

Which counties: by default every blocked county that holds value leads
(--min-leads 100 by default: the forty-one holding a hundred or more); --min-leads 1 widens to every county with a lead;
--all takes the whole ledger. Districts (GCD-…, Bell-Clearwater) are listed
under --districts, since the question there is a district rule, not a county's.

Sending: SMTP over STARTTLS from the environment —
    MAIL_FROM        your address (and the reply-to)
    MAIL_NAME        your name as the sender, e.g. "Ethan Esser"
    SMTP_HOST        e.g. smtp.gmail.com  (Gmail wants an app password)
    SMTP_PORT        587
    SMTP_USER / SMTP_PASS
    MAIL_CC          optional, copied on every request
Nothing is sent without --send, and a county is never sent twice: the sent log
carries the address, the date and the message id. Everything under contacts/ is
gitignored, so addresses and the log stay out of the repository.
"""
from __future__ import annotations
import argparse, csv, json, os, re, smtplib, sys, time
from datetime import date
from email.message import EmailMessage
from email.utils import make_msgid, formatdate

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import call_sheet  # noqa: E402  — the ledger reader and the question splitter

CONTACTS = os.path.join(ROOT, "contacts")
CSV_PATH = os.path.join(CONTACTS, "ordinance_requests.csv")
SENT_PATH = os.path.join(CONTACTS, "ordinance_sent.json")
OUTBOX = os.path.join(CONTACTS, "outbox")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")
COLS = ["county", "leads", "office", "email", "phone", "question", "status"]

SUBJECT = "Public information request - {county} County subdivision and OSSF lot-size rules"

TCEQ_TO = "records@tceq.texas.gov"   # TCEQ Central File Room / public information requests (Office of the Chief Clerk)
TCEQ_SUBJECT = "Public information request - approved county OSSF orders ({n} counties)"
TCEQ_BODY = """\
To the TCEQ Central File Room / Public Information Coordinator,

Under the Texas Public Information Act (Government Code chapter 552), I request copies of the following records held by the Commission's On-Site Sewage Facility program:

1. The current On-Site Sewage Facility (OSSF) order of each county listed below, as approved by the Executive Director under 30 TAC chapter 285 for that county as an authorized agent, together with any approved amendment that sets a minimum lot area or a lot-size table for lots served by an on-site system.
2. Where a county's approved order simply adopts 30 TAC chapter 285 without a lot-area minimum above 30 TAC 285.4 (one acre on a private well, half an acre on public water), a statement to that effect is enough for that county.

Counties ({n}):
{counties}

TCEQ Records Online lists a paper pocket for each of these counties in record series "OCE / On-Site Sewage Facilities County General"; if the approved orders are filed elsewhere in the program's records, please treat this as a request for wherever they are kept. Electronic copies by reply email are preferred; if any charge applies above the statutory no-charge threshold, please send an itemized estimate before proceeding.

Thank you,
{name}
{from_addr}
"""

BODY = """\
{office_greeting}

Under the Texas Public Information Act (Government Code chapter 552), I request copies of the following records of {county} County:

1. The county's current On-Site Sewage Facility (OSSF) order as approved by TCEQ under 30 TAC chapter 285, including any amendment that sets a minimum lot area or lot-size table for lots served by an on-site system.
2. The county's subdivision regulations adopted under Local Government Code chapter 232 (and, if the county is in the Model Subdivision Rules region, its adopted Model Subdivision Rules), including any minimum lot area, minimum lot width, or per-lot water-supply requirement.
3. If neither document sets a lot-area minimum above the state floor in 30 TAC 285.4 (one acre on a private well, half an acre on public water), a short statement to that effect is enough.

The specific question the records need to answer: {question}

Electronic copies (PDF or a link to the adopted instrument on the county's site) are preferred and can be sent to this address. If the request will incur a charge above $40, please send an itemized estimate before proceeding. If any part of the request is unclear, please contact me and I will clarify it rather than have it withdrawn.

Thank you,

{name}
{from_addr}
"""


def rows(min_leads: int, everything: bool, districts: bool) -> list[dict]:
    """The call sheet's rows, filtered to counties (or districts), by leads."""
    out = []
    for r in call_sheet.blocked_rows():
        if r["district_item"] != districts:
            continue
        if not everything and r["leads"] < min_leads:
            continue
        out.append(r)
    return out


def office_of(r: dict) -> str:
    """The office the ledger says to reach, in one line."""
    who = r["who"] or ""
    who = re.sub(r"^(?:call|contact|phone|request .*? from|open .*?, or (?:call|ask) )\s*(?:the\s+)?", "", who, flags=re.I)
    who = re.sub(r"\s*\(?\b(?:\(\d{3}\)\s?|\d{3}[-.])\d{3}[-.]\d{4}\)?", "", who)  # phones are their own column
    who = re.sub(r"\s{2,}", " ", who).strip(" ,;:.")
    # a browser instruction ("open …gov from a normal browser") is not an addressee
    if not who or re.match(r"(open|fetch|reach|pull|download|MAVERICK)\b", who, re.I) or "http" in who or ".gov" in who or ".com" in who:
        return f"{r['name']} County Clerk (records) and the County Judge's office"
    return who[:160]


def clean_question(q: str) -> str:
    """The ledger's question, cut to the sentence that carries the question mark."""
    q = re.sub(r"^(?:and )?ask (?:specifically )?", "", q, flags=re.I)
    if "?" in q:
        q = q[: q.index("?") + 1]
    q = q.strip()
    if q and q[0].islower():
        q = q[0].upper() + q[1:]
    if not q.endswith("?"):
        q = ("Does the county's OSSF order or its chapter 232 subdivision regulations set a minimum lot area for lots on septic, "
             "above 30 TAC 285.4's one acre on a well and half acre on public water, and is it measured gross or net?")
    return q


def salutation(office: str, county: str) -> str:
    """The addressee for the letter's first line: the office, shorn of phone
    numbers, addresses and the ledger's 'or …' alternatives. Pure; unit-tested."""
    o = re.sub(r"\(?\b(?:\(\d{3}\)\s?|\d{3}[-.])\d{3}[-.]\d{4}\)?", "", office or "")
    o = re.split(r"\s+(?:or|/|at|,|for|in)\s+|\s+\(", o, 1)[0].strip(" ,;:.")
    o = re.sub(r"^(?:the\s+)", "", o, flags=re.I)
    if len(o) < 6 or len(o) > 70 or "http" in o or "records)" in o:
        return f"{county} County Clerk"
    return o


def known_email(r: dict) -> str:
    m = EMAIL.findall(" ".join([r.get("what_to_do") or "", r.get("who") or "", r.get("known") or ""]))
    return sorted(set(m))[0] if m else ""


def load_csv() -> dict[str, dict]:
    if not os.path.exists(CSV_PATH):
        return {}
    with open(CSV_PATH, encoding="utf-8", newline="") as fh:
        return {row["county"]: row for row in csv.DictReader(fh)}


def build(min_leads: int, everything: bool, districts: bool) -> list[dict]:
    """Rows merged with whatever the CSV already holds (a filled-in address survives a rebuild)."""
    existing = load_csv()
    out = []
    for r in rows(min_leads, everything, districts):
        prev = existing.get(r["name"], {})
        out.append(dict(
            county=r["name"], leads=r["leads"], office=prev.get("office") or office_of(r),
            email=prev.get("email") or known_email(r),
            phone=prev.get("phone") or "; ".join(r["phones"]),
            question=prev.get("question") or clean_question(r["question"]), status=prev.get("status") or "",
        ))
    return out


def write_csv(data: list[dict]) -> None:
    os.makedirs(CONTACTS, exist_ok=True)
    with open(CSV_PATH, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows({k: row.get(k, "") for k in COLS} for row in data)


def message(row: dict, name: str, from_addr: str, cc: str | None) -> EmailMessage:
    m = EmailMessage()
    m["Subject"] = SUBJECT.format(county=row["county"])
    m["From"] = f"{name} <{from_addr}>" if name else from_addr
    m["To"] = row["email"]
    if cc:
        m["Cc"] = cc
    m["Reply-To"] = from_addr
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=from_addr.split("@")[-1])
    greeting = f"To the {salutation(row['office'], row['county'])},"
    m.set_content(BODY.format(office_greeting=greeting, county=row["county"], question=row["question"],
                              name=name or from_addr, from_addr=from_addr))
    return m


def tceq_message(data: list[dict], name: str, from_addr: str, cc: str | None) -> EmailMessage:
    """The single TCEQ letter: one request for every county's approved OSSF order. Pure; unit-tested."""
    m = EmailMessage()
    m["Subject"] = TCEQ_SUBJECT.format(n=len(data))
    m["From"] = f"{name} <{from_addr}>" if name else from_addr
    m["To"] = TCEQ_TO
    if cc:
        m["Cc"] = cc
    m["Reply-To"] = from_addr
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=from_addr.split("@")[-1])
    counties = "\n".join(f"  - {r['county']} County" for r in sorted(data, key=lambda r: r["county"]))
    m.set_content(TCEQ_BODY.format(n=len(data), counties=counties, name=name or from_addr, from_addr=from_addr))
    return m


def load_sent() -> dict:
    try:
        with open(SENT_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="print the counties, offices, questions and addresses")
    ap.add_argument("--csv", action="store_true", help=f"write {os.path.relpath(CSV_PATH, ROOT)}")
    ap.add_argument("--md", help="write the request list as a markdown page (platform/docs/ordinance-requests.md)")
    ap.add_argument("--draft", action="store_true", help=f"write one .eml per addressed county into {os.path.relpath(OUTBOX, ROOT)}/")
    ap.add_argument("--send", action="store_true", help="send every addressed, unsent county over SMTP")
    ap.add_argument("--county", help="only this county")
    ap.add_argument("--min-leads", type=int, default=100, help="counties holding at least this many value leads (default 100 — the forty-one)")
    ap.add_argument("--all", action="store_true", help="every blocked county, leads or not")
    ap.add_argument("--districts", action="store_true", help="the district items instead of the counties")
    ap.add_argument("--resend", action="store_true", help="send even if the sent log already has the county")
    ap.add_argument("--tceq", action="store_true", help="write the single TCEQ Central File Room request naming every county in the set")
    a = ap.parse_args()
    if not (a.list or a.csv or a.md or a.draft or a.send or a.tceq):
        ap.error("one of --list, --csv, --md, --draft, --send, --tceq")

    data = build(a.min_leads, a.all, a.districts)
    if a.county:
        data = [r for r in data if r["county"].lower() == a.county.lower()]
        if not data:
            raise SystemExit(f"{a.county}: not a blocked county in this set (try --all)")

    if a.list:
        have = sum(1 for r in data if r["email"])
        print(f"{len(data)} {'district' if a.districts else 'county'} request(s), {have} with an address on file, "
              f"{sum(r['leads'] for r in data):,} value leads\n")
        for i, r in enumerate(data, 1):
            print(f"{i:3d}. {r['county']:<16} {r['leads']:5,d} leads  {r['email'] or '— no address yet —':<40} {r['phone']}")
            print(f"       office: {r['office']}")
            print(f"       ask:    {r['question'][:220]}{'…' if len(r['question']) > 220 else ''}")
        return

    if a.tceq:
        os.makedirs(OUTBOX, exist_ok=True)
        m = tceq_message(data, os.environ.get("MAIL_NAME") or "(your name)", os.environ.get("MAIL_FROM") or "you@example.com",
                         os.environ.get("MAIL_CC") or None)
        p = os.path.join(OUTBOX, "TCEQ_central_file_room.eml")
        with open(p, "wb") as fh:
            fh.write(bytes(m))
        print(f"wrote {os.path.relpath(p, ROOT)}: one request to {TCEQ_TO} naming {len(data)} counties "
              f"({sum(r['leads'] for r in data):,} leads) — read it, then send it from your mailbox")
        return

    if a.md:
        os.makedirs(os.path.dirname(a.md), exist_ok=True)
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write(f"# Ordinance records requests — the {len(data)} counties to write to\n\n"
                     f"Generated {date.today().isoformat()} by `platform/bulk/ordinance_requests.py --md` from the research ledger: "
                     f"every blocked county holding {a.min_leads}+ value leads ({sum(r['leads'] for r in data):,} leads together). "
                     "Each gets one Public Information Act request for its OSSF order and its chapter 232 subdivision regulations, "
                     "with the county's own question in the letter. The address column is what the ledger already knew; the rest "
                     "come from the county's site (the County Clerk's records address or the County Judge's office) into "
                     "`contacts/ordinance_requests.csv`, then `--draft` and `--send`.\n\n"
                     "**The one-office route.** Every county below runs its own OSSF program as a TCEQ authorized agent, and "
                     "TCEQ Records Online (records.tceq.texas.gov, record series *OCE / On-Site Sewage Facilities County General*) "
                     "lists a paper pocket for each — Compliance and Correspondence volumes held at the Central File Room in Austin, "
                     "none of it electronic, so nothing downloads from here. One Public Information Act request to TCEQ for the "
                     "approved orders of all these counties reaches the same documents through a single office; "
                     "`--tceq` writes that letter (`contacts/outbox/TCEQ_central_file_room.eml`) naming every county in this set. "
                     "It does not replace the county letters for the chapter 232 subdivision regulations, which TCEQ does not hold.\n\n"
                     "| # | county | leads | write to | email on file | phone | the question the records must answer |\n"
                     "|--:|---|--:|---|---|---|---|\n")
            for i, r in enumerate(data, 1):
                e = lambda x: (x or "").replace("|", "\\|")
                fh.write(f"| {i} | {r['county']} | {r['leads']:,} | {e(r['office'])} | {e(r['email']) or '—'} | {e(r['phone'])} | {e(r['question'])} |\n")
        print(f"wrote {os.path.relpath(a.md, ROOT)}: {len(data)} rows")
        return

    if a.csv:
        write_csv(data)
        print(f"wrote {os.path.relpath(CSV_PATH, ROOT)}: {len(data)} rows, "
              f"{sum(1 for r in data if r['email'])} with an address — fill the blank email column and re-run --draft")
        return

    from_addr = os.environ.get("MAIL_FROM", "")
    name = os.environ.get("MAIL_NAME", "")
    cc = os.environ.get("MAIL_CC") or None
    addressed = [r for r in data if r["email"]]
    if not addressed:
        raise SystemExit("no row has an email address — fill contacts/ordinance_requests.csv first (--csv writes the skeleton)")

    if a.draft:
        os.makedirs(OUTBOX, exist_ok=True)
        for r in addressed:
            m = message(r, name or "(your name)", from_addr or "you@example.com", cc)
            p = os.path.join(OUTBOX, f"{r['county'].replace(' ', '_')}.eml")
            with open(p, "wb") as fh:
                fh.write(bytes(m))
        print(f"{len(addressed)} draft(s) in {os.path.relpath(OUTBOX, ROOT)}/ — open one, then --send")
        return

    # --send
    missing = [k for k in ("MAIL_FROM", "SMTP_HOST", "SMTP_USER", "SMTP_PASS") if not os.environ.get(k)]
    if missing:
        raise SystemExit("set " + ", ".join(missing) + " in the environment before --send (see the module docstring)")
    sent = load_sent()
    todo = [r for r in addressed if a.resend or r["county"] not in sent]
    if not todo:
        print("nothing to send: every addressed county is in the sent log (use --resend to send again)")
        return
    host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=60) as s:
        s.starttls()
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        for r in todo:
            m = message(r, name, from_addr, cc)
            s.send_message(m)
            sent[r["county"]] = {"to": r["email"], "cc": cc, "date": date.today().isoformat(),
                                 "message_id": m["Message-ID"], "subject": m["Subject"]}
            with open(SENT_PATH, "w", encoding="utf-8") as fh:
                json.dump(sent, fh, indent=1, sort_keys=True)
            print(f"sent  {r['county']:<16} -> {r['email']}")
            time.sleep(2)   # a polite gap; some SMTP hosts rate-limit bursts
    print(f"{len(todo)} sent; log in {os.path.relpath(SENT_PATH, ROOT)}")


if __name__ == "__main__":
    main()
