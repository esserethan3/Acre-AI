# Tax delinquency research log

One entry per county examined. Every claim here has a URL that was actually
fetched and a note of what was seen in it; the same evidence lives in
`data/tax_delinquency/sources.yaml`, which is the machine-readable copy.

Counties absent from this file are `NOT_RESEARCHED` — not "no data".

---

## Dallas County — CONFIRMED_AUTOMATED
*Verified 2026-09-10*

**Collector:** Dallas County Tax Office (John R. Ames, Tax Assessor/Collector).
**Appraisal district:** Dallas Central Appraisal District.

**Source:** the **TRW file**, a weekly fixed-width ASCII export.
Landing page: `https://www.dallascounty.org/departments/tax/tax-roll.php`.
The page states the file holds *"information related to current and delinquent
accounts collected by the Dallas County Tax Office"*, created weekly on Fridays
and published the following Monday. Free, no login.

**Delinquency:** confirmed. The county publishes a help article titled
*"Questions regarding the TRW file (delinquent tax roll)"* stating *"The
DUE-DATE of the account will be a prior date if the account is delinquent."*
That is the county's own reading of its own file, and it is what the
`past_due_date_with_balance` rule encodes. (That article returned HTTP 503 on
direct fetch; text captured via the county's indexed summary — re-verify before
relying on further detail from it.)

**Layout:** published, 41 fields — `3_Tax_Roll_TRW_File_Layout_v3.pdf`.
Delinquency-bearing fields: 12 DUE-DATE, 14 LEVY-BALANCE, 15 SUIT (`A,J,L` if
suit pending), 16 CAUSENO, 17 BANKCODE, 19 ATTORNEY (33.07 date set),
20 COURT-COST, 21 ABSTRACT-FEE, 22 DEFERRAL (`D`), 24 SPLIT-PMTFLAG,
36 PAYMENT AGREEMENT, 37 TOT_AMT_DUE.

**Identifier:** field 4 `TAX-UNIT-ACCT` ("Appraisal District No.") is 34 chars
holding a 17-character DCAD account — **joins directly to ACRE's Dallas apn**,
which is 17 characters on all 693,556 parcels.

**Taxing units:** `5_Entities_Collected_...v11.pdf` maps 93 jurisdiction codes
to names and kinds (1002 Dallas County, 1021 Dallas County Hospital District,
1031 Dallas College, 1102 Dallas ISD, 1208 City of Dallas, plus cities, school
districts, MUDs, levee and flood districts and PIDs). Parsed to
`data/tax_delinquency/units/Dallas.json`.

**Two things the bytes taught that the layout did not:**
1. Amounts are zero-padded integers with **implied 2 decimals** — `LEVY`
   `00000002003` is $20.03. Read as a plain number it is $2,003.00, a
   hundredfold overstatement on every row.
2. `SUIT` holds `A`, `J` or `L` — none truthy to any general rule. Without the
   county's own value set, all 237,400 suit rows read as "no suit".

**Run, 2026-09-08 file:** 5,247,132 rows, 0 wrong-length, 1,423 rejected
(no account in the mapped column). 959,695 distinct accounts, of which 690,295
match an ACRE parcel — **99.5% of ACRE's 693,556 Dallas parcels**. Tax years
1974–2025. **30,221 parcels carry a delinquency or a deferral**: 22,418
DELINQUENT, 3,688 DELINQUENT_TAX_SUIT, 4,115 DEFERRED. $538.5M outstanding.
3,859,462 rows correctly left UNKNOWN.

**Note on the 72% figure:** 72% is the share of the *file's accounts* that
match a parcel. It is not the coverage figure. The file also carries personal
property, mineral and mobile-home accounts, which are not parcels — which is
also why only 26,106 of the 90,298 delinquent accounts are ACRE parcels.

---

## Tarrant County — CONFIRMED_DOWNLOAD
*Verified 2026-09-10*

**Collector:** Tarrant County Tax Assessor-Collector.

**Source:** the weekly **Tarrant County Tax Roll**, `TaxRoll<YYYYMMDD>.zip`.
Landing page: `.../tax/property-tax/tarrant-county-tax-roll.html`. *"The Tax
Roll includes information related to current and delinquent accounts collected
by the Tarrant County Tax Office."* ~2 million records; Master, Receivable and
Text files. Free from the website; $100 only for CD or FTP delivery. Verified
reachable: HTTP 200, `application/zip`, 419,209,636 bytes.

**Delinquency:** confirmed, and better documented than any other source read so
far. The published 9-page record definition gives `REC.DAT` an explicit
**Delinquency Date** (pos 91), **33.07 Date** (101), **Judgment Date** (111),
**Lawsuit Number** (121), **Bankruptcy Number** (149) and **Installment Flag**
(234); `MASTER.DAT` carries **Start/End Deferral** dates (515, 525). That is
every distinction the data model needs, stated by the county rather than
inferred.

**Blocker — identifier mismatch, unresolved.** The roll keys on an 11-digit
Tax Account Number. ACRE's Tarrant apn is `14437-2-1` style, 4–18 chars, with
only 6 of 689,838 all-digit. A crosswalk must be built from `MASTER.DAT`'s
*Appraisal District Number* (pos 169, 30 chars) before ingestion. Until then
this is CONFIRMED_DOWNLOAD, not CONFIRMED_AUTOMATED.

---

## Harris County — CONFIRMED_PORTAL
*Verified 2026-09-10*

**Collector:** Harris County Tax Assessor-Collector.

**Source:** `hctax.net/Property/DelinquentTax` — a Delinquent Tax Statement
Search producing a per-account PDF (`/Property/DelPdf?Account=...`).
Delinquency **is** exposed per account, so the portal is confirmed.

**No bulk route found** on the tax office site. Walking 536,511 accounts one
request at a time would be abusive and is not attempted. The page links the
county's own Public Information Request system, which is the correct path;
a request template is generated at
`records_requests/harris_delinquent_tax_roll_request.txt`. **Not sent.**

---

## Bexar County — PARTIAL
*Verified 2026-09-10*

**Collector:** Bexar County Tax Assessor-Collector (Albert Uresti).

The county's Property Tax page links its Property Tax Search to a **contracted
host**, `bexar.acttax.com/act_webdev/bexar/index.jsp`. Because the county links
it as its public tax system, it counts as an official source under the source
hierarchy. The page states *"The Tax Code requires that all past due accounts
be assessed penalty and interest."*

**Why PARTIAL and not CONFIRMED_PORTAL:** it is **not yet verified** that the
account view labels prior-year delinquency rather than only a current balance.
That check is the next step. No bulk route was found. A per-account *Written
Statement Regarding Delinquent Taxes* exists but costs a $10 statutory fee with
10 business days' processing — a certificate, not a dataset.

Bexar is ACRE's largest county (703,258 parcels) and is therefore the
highest-value county still open. Its apn format (`NNNNN-NNN-NNNN`) matches the
CAD geo id directly, so if a bulk source is obtained the join is trivial.
A request template is generated. **Not sent.**

---

## Method, for whoever continues this

Per county, in order: (1) identify the collector and the appraisal district;
(2) look for bulk/API/download on official `.gov`/`.us` pages; (3) inspect the
fields and the identifier; (4) decide automation feasibility; (5) validate
against sample records; (6) set the status. Do not stop at step 1 — finding a
tax website is not a status.

`cli.py next` gives the queue, ACRE's own counties first. The registry is the
checkpoint; a session resumes rather than restarting.
