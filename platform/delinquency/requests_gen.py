#!/usr/bin/env python3
"""
requests_gen — the Public Information Act request for a county whose
delinquent roll is not published electronically, and the tracker that follows
it.

NOTHING HERE SENDS ANYTHING. It writes a text file and a row in a CSV. No
email, no form, no contact with any office — a request is sent by a person,
and `request_sent` is only ever set by a person telling us it was.

The request asks for records that ALREADY EXIST in the office's system. That
distinction is the whole tactic: under Gov't Code 552.002 a governmental body
must produce existing records, and under 552.231 it may decline to create a
new report or perform custom analysis. Asking for "a list of everyone more
than two years behind" invites a refusal; asking for the cumulative delinquent
tax roll in its native export format does not.

AND THE ROLL IS NOT DISCRETIONARY. Tax Code 33.03(a): "Each year the collector
for each taxing unit shall prepare a current and a cumulative delinquent tax
roll for the taxing unit." Verified against the Legislature's own text at
tcss.legis.texas.gov/resources/TX/htm/TX.33.htm on 2026-09-11. That single
sentence changes what a records request is: we are not asking whether such a
record exists, we are asking for one the collector is required by statute to
prepare, every year, for every taxing unit it collects for. Every county now
sitting at RECORDS_REQUEST_REQUIRED is in that position — the roll exists, it
is simply not published.

33.03(b), added by S.B. 539 of the 88th Legislature and effective 1 January
2024, requires the roll to INDICATE deferral or abatement under 33.06 (elderly,
disabled, or disabled-veteran homestead) or 33.065 (appreciating homestead).
That is the same distinction this project keeps between DELINQUENT and
DEFERRED, and it means a roll for 2024 or later should carry a deferral flag.
Where one does not, that is a question worth asking rather than an absence to
assume.
"""
from __future__ import annotations
import csv, os
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REQUESTS = os.path.join(ROOT, "records_requests")
TRACKER = os.path.join(ROOT, "data", "tax_delinquency", "records_requests.csv")
COLUMNS = ["county", "county_fips", "office", "contact_page", "request_generated", "request_file",
           "queue", "fee_estimate", "request_sent", "date_sent", "response_due_date",
           "response_received", "response_date", "file_received", "format", "responsive_records",
           "appeal_needed", "status", "notes"]

# WHICH QUEUE A COUNTY IS IN, and the point is that most are not in the first.
#
#   READY_TO_SEND        we have established, from the county's own pages, that
#                        no usable public bulk source exists. The letter is
#                        written and a person can send it today.
#   NEEDS_MORE_RESEARCH  a plausible route has not been exhausted — a portal
#                        whose account view was never read, a vendor question
#                        that covers several counties at once.
#   DO_NOT_REQUEST_YET   we have NOT established that the records are
#                        unpublished. Every BLOCKED county is here: the county's
#                        site refuses this environment, so asking an office for
#                        records it may already publish would be careless and
#                        would spend the office's time on our network problem.
QUEUES = ("READY_TO_SEND", "NEEDS_MORE_RESEARCH", "DO_NOT_REQUEST_YET")

# Gov't Code 552.221(d): "promptly" and, if the records cannot be produced
# within ten business days, a written date. Ten business days is the working
# expectation a tracker should show, and it is a REMINDER TO A PERSON, not a
# deadline this code enforces on anyone.
RESPONSE_BUSINESS_DAYS = 10


def response_due(sent: str, business_days: int = RESPONSE_BUSINESS_DAYS) -> str:
    """The tenth business day after a date, ISO. Weekends only — state holidays
    are not modelled, so treat this as the earliest date to follow up, never as
    a legal deadline."""
    from datetime import date as _d, timedelta
    try:
        d = _d.fromisoformat(str(sent)[:10])
    except ValueError:
        return ""
    left = business_days
    while left:
        d += timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d.isoformat()

TEMPLATE = """PUBLIC INFORMATION ACT REQUEST — DELINQUENT TAX ROLL
County: {county} County, Texas
Office: {office}
{contact_line}Prepared: {today}
Prepared by ACRE AI for submission by a person. NOT SENT.

---

To the Public Information Officer, {office}:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting an electronic copy of the current and cumulative delinquent tax
roll maintained by your office for real-property accounts, covering the taxing
units for which your office performs tax collection.

Please provide the records in their existing native electronic format —
CSV, XLSX, TXT, DBF, a database export, or any other machine-readable form
your system already produces. A fixed-width or delimited extract is entirely
acceptable, as is a copy of the file your office provides to its delinquent
tax collection attorneys.

I am requesting EXISTING RECORDS. I am not asking your office to create a new
report, perform custom analysis, or answer questions about the data. If the
information exists in more than one file, a copy of each is sufficient.

Section 33.03 of the Tax Code provides that "[e]ach year the collector for
each taxing unit shall prepare a current and a cumulative delinquent tax roll
for the taxing unit", and, for tax years from 2024 onward, that the collector
"shall indicate on each delinquent tax roll for the taxing unit that a
delinquent tax included on the roll is deferred or abated under Section 33.06
or 33.065, if applicable." I am asking for that roll, in the form your office
already keeps it.

Where your system maintains them, please include the fields associated with
each delinquent account:

  - property or account number, and any second identifier (geographic ID,
    property ID, or the appraisal district's account number)
  - legal description
  - situs address
  - taxing unit
  - tax year
  - base tax amount
  - penalty and interest
  - attorney or collection fees
  - total amount due
  - the date the account became delinquent
  - any deferral, abatement, instalment agreement, tax suit, or pending tax
    sale status your office records against the account

If this information is already published as a bulk download or through a
public data portal, please simply tell me where that file is; that would fully
satisfy this request and cost your office nothing further.

If any portion of the request is withheld, please cite the specific exception
relied on. If responsive records exist in a format that would require a
programming or manipulation charge under Section 552.231, please tell me
before incurring it, and describe what standard export formats are available
instead.

If charges will exceed $40, please provide an itemized estimate before
proceeding, as provided by Section 552.2615.

Thank you for your assistance.

---
NOTES FOR THE SENDER
{notes}
"""


def slug(name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in name.strip().lower()).strip("_")


def generate(county: str, county_fips: str, *, office: str | None = None,
             contact_page: str | None = None, notes: str | None = None,
             directory: str = REQUESTS) -> str:
    """Write the request file and return its path. Overwrites its own previous
    version — this is a template, not a snapshot."""
    office = office or f"{county} County Tax Assessor-Collector"
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"{slug(county)}_delinquent_tax_roll_request.txt")
    body = TEMPLATE.format(
        county=county, office=office, today=date.today().isoformat(),
        contact_line=(f"Contact page: {contact_page}\n" if contact_page else ""),
        notes=notes or ("- Confirm the office address or the online PIA form on the county's own site before sending.\n"
                        "- Some counties collect only for the county itself; school and city taxes may sit with\n"
                        "  separate collectors, each needing its own request."))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


# A SECOND KIND OF REQUEST, TO A DIFFERENT OFFICE. Denton's and Kendall's
# delinquent files are on hand and readable; what is missing is the appraisal
# district's own table saying which Property ID is which parcel. That is asked
# of the district, not the collector, and it is a request for an EXISTING
# export — every PACS and TrueProdigy district's appraisal-roll export already
# carries both identifiers side by side.
CROSSWALK_TEMPLATE = """PUBLIC INFORMATION ACT REQUEST — APPRAISAL ROLL EXPORT (ACCOUNT-TO-PARCEL IDENTIFIERS)
County: {county} County, Texas
Office: {office}
{contact_line}Prepared: {today}
Prepared by ACRE AI for submission by a person. NOT SENT.

---

To the Public Information Officer, {office}:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting an electronic copy of the district's current appraisal roll
export for real-property accounts, or, if it is simpler for your office, only
the columns of that export that identify each account:

  - the district's Property ID (account number), and
  - the Geographic ID / parcel number for the same account, and
  - any other identifier your system keeps for the account (a legacy
    account number, a map-block-lot key, or the tax office's account key).

I am requesting EXISTING RECORDS in their existing native electronic format —
the appraisal export your system already produces (for PACS districts, the
"Appraisal Export" property file; for TrueProdigy districts, the property
roll export), or any CSV, TXT, XLSX or database extract that carries the
columns above. I am not asking your office to create a new report or to
perform analysis. Owner names, mailing addresses and values are not needed
for this request; if omitting them is simpler, please omit them.

Why the identifiers alone are enough: the {collector} publishes its
delinquent tax file and identifies each account by the district's Property
ID (for example "{sample_account}"), while the statewide parcel layer
identifies the same land by the Geographic ID (for example "{sample_parcel}").
Without the district's own table saying which is which, the two cannot be
joined responsibly.

If this export is already published as a bulk download or through a public
data portal, please simply tell me where that file is; that would fully
satisfy this request and cost your office nothing further.

If any portion of the request is withheld, please cite the specific exception
relied on. If responsive records exist only in a format that would require a
programming or manipulation charge under Section 552.231, please tell me
before incurring it, and describe what standard export formats are available
instead. If charges will exceed $40, please provide an itemized estimate
before proceeding, as provided by Section 552.2615.

Thank you for your assistance.

---
NOTES FOR THE SENDER
{notes}
"""


def generate_crosswalk(county: str, county_fips: str, *, district: str, collector: str,
                       sample_account: str, sample_parcel: str, contact_page: str | None = None,
                       notes: str | None = None, directory: str = REQUESTS) -> str:
    """Write the crosswalk request and return its path. A template, overwritten
    on regeneration, never sent by this code."""
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"{slug(county)}_cad_account_crosswalk_request.txt")
    body = CROSSWALK_TEMPLATE.format(
        county=county, office=district, collector=collector, today=date.today().isoformat(),
        sample_account=sample_account, sample_parcel=sample_parcel,
        contact_line=(f"Contact page: {contact_page}\n" if contact_page else ""),
        notes=notes or "- Confirm the district's PIA contact on its own site before sending.")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


def track(county: str, county_fips: str, *, office: str | None = None, contact_page: str | None = None,
          request_file: str | None = None, status: str = "GENERATED", notes: str = "",
          queue: str = "NEEDS_MORE_RESEARCH", fee_estimate: str | None = None,
          path: str = TRACKER) -> None:
    """Upsert the county's row. NEVER sets request_sent — only a person does
    that, by editing this file or passing it explicitly elsewhere.

    `fee_estimate` distinguishes NOT SUPPLIED (None — keep whatever is there,
    which may be a person's own entry) from SUPPLIED AS NOTHING ("" — the
    caller looked and there is no fee, so clear it). Without that distinction a
    derived field cannot be corrected: three counties' tax LEVIES were recorded
    as fee estimates, and re-deriving them as empty left the wrong numbers in
    place because empty read as "no opinion"."""
    rows, seen = [], False
    if os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    for r in rows:
        if r.get("county") == county:
            r.update({"county_fips": county_fips, "office": office or r.get("office", ""),
                      "contact_page": contact_page or r.get("contact_page", ""),
                      "request_generated": date.today().isoformat(),
                      "request_file": request_file or r.get("request_file", ""),
                      "queue": queue or r.get("queue", ""),
                      "fee_estimate": (r.get("fee_estimate", "") if fee_estimate is None
                                       else fee_estimate),
                      "status": status, "notes": notes or r.get("notes", "")})
            # A person's own entries are never overwritten by a regeneration.
            if r.get("date_sent") and not r.get("response_due_date"):
                r["response_due_date"] = response_due(r["date_sent"])
            seen = True
    if not seen:
        rows.append({"county": county, "county_fips": county_fips, "office": office or "",
                     "contact_page": contact_page or "", "request_generated": date.today().isoformat(),
                     "request_file": request_file or "", "queue": queue,
                     "fee_estimate": fee_estimate or "", "request_sent": "no", "date_sent": "",
                     "response_due_date": "", "response_received": "no", "response_date": "",
                     "file_received": "no", "format": "", "responsive_records": "",
                     "appeal_needed": "no", "status": status, "notes": notes})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in sorted(rows, key=lambda x: x.get("county", "")):
            w.writerow({k: r.get(k, "") for k in COLUMNS})
    os.replace(tmp, path)
