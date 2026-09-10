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
"""
from __future__ import annotations
import csv, os
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REQUESTS = os.path.join(ROOT, "records_requests")
TRACKER = os.path.join(ROOT, "data", "tax_delinquency", "records_requests.csv")
COLUMNS = ["county", "county_fips", "office", "contact_page", "request_generated", "request_file",
           "request_sent", "date_sent", "response_received", "response_date", "file_received",
           "format", "status", "notes"]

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


def track(county: str, county_fips: str, *, office: str | None = None, contact_page: str | None = None,
          request_file: str | None = None, status: str = "GENERATED", notes: str = "",
          path: str = TRACKER) -> None:
    """Upsert the county's row. NEVER sets request_sent — only a person does
    that, by editing this file or passing it explicitly elsewhere."""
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
                      "status": status, "notes": notes or r.get("notes", "")})
            seen = True
    if not seen:
        rows.append({"county": county, "county_fips": county_fips, "office": office or "",
                     "contact_page": contact_page or "", "request_generated": date.today().isoformat(),
                     "request_file": request_file or "", "request_sent": "no", "date_sent": "",
                     "response_received": "no", "response_date": "", "file_received": "no",
                     "format": "", "status": status, "notes": notes})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in sorted(rows, key=lambda x: x.get("county", "")):
            w.writerow({k: r.get(k, "") for k in COLUMNS})
    os.replace(tmp, path)
