# TCEQ's reclaimed-water authorizations: send packet (round 6, step 55)

**Sent on 2026-10-31** by e-mail to openrecs@tceq.texas.gov, by Claude Code from Ethan's Gmail at his instruction (no form
was submitted). The text sent is `sent/2026-10-31/10_texas_commission_on_environmental_quality_public_information_officer.txt`:
the letter below, signed, and asking also for the authorizations themselves if no list is kept, the reclaimed-water volume
reports under 30 TAC § 210.36, and the reclaimed water production facility authorizations under Chapter 321, Subchapter P.
The reply is due 2026-11-17. What follows is the packet as prepared. Prepared 2026-10-31 from `platform/docs/reclaimed-water-request.md` (2026-09-18), which sets out
why the request is needed: TCEQ's reclaimed-water page and its two data indexes publish no list of who holds a Chapter
210 authorization.

**Checked on 2026-10-31, before this packet:**
- Ethan's Gmail holds no thread with TCEQ's public information office, and none about Chapter 210, reclaimed water or a
  reuse authorization, in the last 180 days.
- The one thread a search for TCEQ and "public information" turned up is a county clerk's reply in the deed-records
  campaign, a different office.

So TCEQ has not been asked, and would not be asked twice. The rules in `records_requests/deeds/EMAIL_RULES.md` hold
here too: this is a draft until Ethan sends it, no form or portal is submitted without his review, and no charge is
accepted without him.

## The channel TCEQ designates

From TCEQ's page "Make a Public Information Request"
(https://www.tceq.texas.gov/agency/data/records-services/reqinfo.html), read 2026-10-31. TCEQ takes a request only by
these means; under Gov't Code § 552.234(d) it need not answer one sent any other way:
- **its online form**, https://www2.tceq.texas.gov/pircs/index.cfm (the page's "Submit an online Public Information
  Request");
- **a written request, by e-mail** to openrecs@tceq.texas.gov, either on its Public Information Request Form
  (https://www.tceq.texas.gov/downloads/agency/data/records-services/orr-request.pdf) or self-composed in any legible
  format;
- **by fax** to 512-239-6736;
- **by mail** to the Public Information Officer, MC 197, Texas Commission on Environmental Quality, P.O. Box 13087,
  Austin, Texas 78711-3087;
- **by hand** to the Public Information Officer, TCEQ, 12100 Park 35 Circle, Building A, Austin, Texas 78753.

**Suggested: e-mail to openrecs@tceq.texas.gov, the letter below as the body.** The request and TCEQ's answers then
stay in one thread in Ethan's mailbox. If the online form is used instead, paste the same text into its description
field.

## TCEQ's charges, as its page states them

| The estimated cost | What TCEQ does |
|---|---|
| under $15 | it fulfills the request free of charge |
| $15 to under $40 | it fulfills it and sends an invoice, payable in 30 days. It sends an estimate first only if one is asked for, and the letter asks for one |
| $40 to under $100 | it sends an estimate, which must be accepted in writing within 10 business days, or the request is withdrawn |
| $100 or more | it sends an estimate and an invoice for a 50% deposit, payable within 10 business days, or the request is withdrawn |

The letter asks for an estimate before any charge at all, so no invoice should arrive unasked. An estimate comes to
Ethan, and only he accepts, narrows or lets it lapse. Since 2026-11-01, when he said "i dont care what it cost", an
acceptance is drafted the same day in TCEQ's thread for him to send, and a deposit or invoice goes to him to pay (the
status doc, round 6 step 55, "Fees").

## The letter

- *Subject:* Public Information Act request: list of reclaimed water authorizations under 30 TAC Chapter 210

```text
To the Public Information Officer:

Under the Texas Public Information Act, Chapter 552 of the Government Code, I
am requesting copies of existing records the Commission keeps in administering
30 TAC Chapter 210, Use of Reclaimed Water, in their existing electronic format
where one exists (a database export, spreadsheet, CSV or delimited text):

  1. A LIST OF AUTHORIZATIONS granted under Chapter 210: the municipal
     reclaimed water authorizations (Subchapters A-D, applied for on Form
     TCEQ-20427) and the industrial reclaimed water authorizations
     (Subchapters A, B and E, applied for on Form TCEQ-20094). For each, where
     the Commission keeps these fields: the authorization number, the
     provider, the associated wastewater permit number (WQ, TPDES or NPDES),
     the county, the date granted, the type or level (Type I or Type II
     municipal; Level I or Level II industrial), the approved uses, and
     whether the authorization is current.

  2. If the Commission keeps that list in a database or spreadsheet, an
     export in its existing format. If it does not keep such a list, a
     statement to that effect, and the record series or file location where
     individual Chapter 210 authorizations are kept, so that any later
     request can be narrowed to them.

I am requesting EXISTING RECORDS. I am not asking the Commission to create a
report, compile information it does not already keep together, or answer
questions. If any of this is already published online, a link is a complete
answer.

I am NOT requesting the reuse contracts between providers and their
customers, the operation and maintenance plans, or the applications
themselves.

Before any charge is incurred, whatever the amount, please send an itemized
estimate of charges under Section 552.2615. I will reply in writing to accept
it or narrow the request. Delivery by e-mail is preferred.

Thank you.

[your name]
[the e-mail address you send from]
```

## After sending

1. **Tell Claude Code the date sent, and how** (e-mail, the online form and its reference number, or mail). It goes in
   `tceq_reclaimed_request_log.csv`.
2. **The reply date:** `python3 records_requests/water/pia_due.py --log records_requests/water/tceq_reclaimed_request_log.csv`
   sets it to the tenth business day after sending. By then the Act expects the records, or a written date for them.
3. **When TCEQ answers:**
   - an estimate goes to Ethan, and none is accepted without him (since 2026-11-01: an acceptance is drafted the same
     day for him to send, and a deposit or invoice goes to him to pay);
   - a statement that no list exists is logged as TCEQ's, dated, with the record series it names;
   - a list goes in with `python3 platform/bulk/import_reclaimed_auth.py --file <the file> --received YYYY-MM-DD
     --request-ref <TCEQ's reference>`. That joins each authorization on its permit or PWS number, never on a name,
     and the wastewater-outfalls line renders what it reaches (`platform/docs/reclaimed-water-request.md`).

## What an answer would and would not establish

- It would say **who is authorized to supply reclaimed water, where, and at what type or level**: the half that the
  rules TCEQ publishes leave out.
- It would **not** give a volume. An authorization is permission to reuse, not a quantity.
- It would **not** show availability to any property. An authorized provider has not agreed to supply anyone, and
  Level I industrial water used on site needs no authorization at all, so absence from the list is not absence of
  reuse.
