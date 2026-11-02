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

---

# Session 2 — 2026-09-11

## Travis County — CONFIRMED_AUTOMATED
Collector: Travis County Tax Office. Source: the tax office's own open-data CSV,
`tax-office.traviscountytx.gov/voterdata/TaxDelqOpenData.csv`, Last-Modified
2026-09-09, with a published field-by-field layout PDF.

8,258 delinquent accounts, one row each. **7,401 parcels matched (90.5% of
records, 90.0% of source dollars — the two rates agreeing is the check that
matters).** $73.2M of $81.4M. 120 parcels in tax suit. Years 1990–2024.

*Identifier, derived from the layout then verified:* the 14-digit account is
`0` + a 9-digit property id + a 4-digit sequence (trailing `0000` on 95.6%),
and the 9-digit id is ACRE's Travis apn.

*Two caveats the county states itself:* a Cause # "does not guarantee suit has
been or will be filed", so suit comes from Judgement Date instead; and a blank
1st-Year-Delinquent means "fees only, no taxes", which is why 56% of records
carry no year.

*Completeness NOT independently verified* — no county-published delinquent
count exists to check 8,258 against, and the open-data portal's Delinquent
Parcels page is marked Expired.

## Collin County — CONFIRMED_AUTOMATED
Collector: Collin County Tax Assessor-Collector. Source: a dedicated
`delinquent-tax-roll.zip`, four members — AM master, AR receivable, AS a
year-by-year summary the county computes itself, TU the taxing-unit codes.

**RECONCILES TO THE CENT.** The AS member totals 240,712 receivables and
$55,662,412.95, and every year from 1989 to 2025 agrees exactly with the AR
detail. (A first attempt showed a suspicious exact 2× discrepancy; that was my
own error — the AS file ends with an `ALL` grand-total row I had summed
alongside the per-year rows.)

72,078 real-property rows, 55,312 matched (76.7%), **6,137 parcels**, 396 in
suit, $30.1M, years 1989–2025. 168,634 personal-property and mineral rows
excluded by design.

*Identifier:* the account prefix is the property type — `P` personal (12,222)
and `M` mineral (669) match **zero** ACRE parcels, which is exactly what a
business's personal-property debt should do against a land parcel; `R` real
(9,689) matches once separators are stripped.

*Limitation:* deferral is not captured — the deferral dates live in the AM
master and this layer reads AR, so a Collin deferral currently reads as
ordinary delinquency.

## Denton County — CONFIRMED_DOWNLOAD (identifier blocked)
Page titled "Tax Roll Data – Current & Delinquent"; the county cites Tax Code
1.10 as the mandate. Two dated archives on a public HTTPS directory:
`AM/AR/AS/TU` is the **attorney (delinquent)** file, `MM/MR/MS/TU` the
**mortgage (full)** roll. 223,564 receivable rows, all exactly 224 bytes.

**Its AR layout is byte-identical to Collin's** — the same tax-software vendor
ships Master/Receivable/Statistic/TaxUnit to Tarrant, Collin and Denton, so one
adapter shape already serves three counties.

*Blocker:* the master's "Appraisal District Number" was tested as a crosswalk
and rejected — it is heterogeneous (`0181710-0172652-RI`, `637940DEN`,
`M1057-000F32-2005`) and matches 2.5%.

*Security note:* the county prints SFTP credentials on its own page. They are
**not** stored here; the HTTPS directory serves the same files without them.

## Bell County — CONFIRMED_DOWNLOAD (identifier blocked)
**The collector is the appraisal district** — Bell County contracts collection
to the Tax Appraisal District of Bell County, so the delinquent roll lives on
the CAD's data portal, not the assessor-collector's site. A good illustration
of why the collector must be identified rather than assumed.

`BellCAD_Delinquent_Roll_Condensed_20260717.xlsx`, 18,867 rows, opened and
inspected. An explicit `prop_type` column splits Real Property 8,307 /
Personal 5,074 / Auto 3,114 / MH 2,372, and the 10,559 non-real ids match zero
ACRE parcels.

*Blocker:* `prop_id` matched ACRE's Bell apn 0% raw and 0% zero-padded to
8/9/10/11/12 characters. ACRE's Bell key is a geo id — agreeing with the note
already in `data/taxroll/sources.yaml`. The 144 raw coincidental matches
(1.7%) are numeric collisions and are not used.

*New format:* `years_owed` is a **range string** on 8,466 rows (`2016-2021`).

## Williamson County — CONFIRMED_DOWNLOAD (not yet parsed)
"Current Year and Prior Taxes Due", zip and Excel, dated 2026-09-08, plus a
Tax File Layout PDF. Fetched and opened: 109,659,678 bytes of fixed-width text.
Offsets deliberately **not** inferred from sample rows — the layout PDF is read
first or not at all.

## El Paso County — RECORDS_REQUEST_REQUIRED
An **El Paso Consolidated Tax Office** (city, county and districts together, so
one request covers more units than in a split-collector county). A complete
Delinquent Tax Roll exists as a named product for a **$73.20** cost-recovery
fee, Excel or zipped text, ~2 business days. Source quality is fine; it simply
cannot be fetched.

## Fort Bend, Galveston — PARTIAL (shared vendor question)
Both link the **ACT (acttax.com)** contracted portal as their public tax
system, as Bexar does. The portal's landing page documents only its search
interface and says nothing about whether an account view labels prior-year
delinquency. All three stay PARTIAL on that same unanswered question; walking
accounts to answer it would be abusive.

## Montgomery County — RECORDS_REQUEST_REQUIRED
The only delinquency-adjacent products are **Tax Trust Listings** and
foreclosure-sale information. Those are not full delinquency coverage — a
tax-trust list is property already struck off, the far end of the process, and
a parcel can be delinquent for years without appearing on it.

## Hidalgo County — RECORDS_REQUEST_REQUIRED (weakly researched)
Search surfaced the appraisal district's portals, not the assessor-collector's
own data products. The collector holds the delinquent roll, so the request is
addressed there. **Re-check before relying on this** — the tax office's own
site was not reached directly.

## Hays County — RECORDS_REQUEST_REQUIRED
Nothing published beyond the statutory delinquency explanation and links to
search tools. ACRE-relevant Hill Country, so worth a call as well as a letter.

## Comal County — PARTIAL
The tax office publishes a page named `DelinquentTaxRoll.html` — a promising
signal — but the fetch returned HTTP 503 and **the contents were not seen**.
Not promoted on a page title; that is the whole point of the evidence rule.
Retry is the next step.

## Cameron County — CONFIRMED_AUTOMATED
Tenth-largest county in ACRE (175,338 parcels), and the **second distinct
vendor layout** this project has met. The tax office's "Property Taxes Reports
& Data" page publishes *Weekly* and *Monthly* "Tax Current Year and Prior Year
Delinquent" files as zipped TXT and XLSX, a **Summary** workbook, and the
layout workbook — one sheet, named **"EZ-TAX 3.6"**, 248 fields with an
explicit `Decimals` column.

*Shape:* one 3,082-byte record per **account and tax year**, with **twenty
fixed 118-byte taxing-unit blocks** from offset 722 (entity, BASETAX DUE,
BASETAX PAID, PENALTY/INTEREST BALANCE, ATTFEE BALANCE, five ADAMT balances).
336,881 records, all exactly 3,082 bytes but one. Six blocks is the commonest
row; eleven the most seen.

*Identifier:* the 16-digit account is ACRE's Cameron apn with the dashes
removed — **174,371 of 175,338 parcels (99.4%)**.

*The delinquency line, and who drew it.* The county's title is the rule: prior
years are "Delinquent", the current year is not. The data agrees — every year
before 2025 carries a balance on ~100% of its rows, while 2025 is 222,900 rows
of which only 20,886 owe anything. And the county's own Summary workbook
settles it outright by publishing **DELDUE** and **CURDUE** per account:

> the parser's prior-year total equals DELDUE **to the cent on 31,431 of the
> summary's 31,753 accounts (99.0%)**, and the 2025 balances are in CURDUE.

So 20,886 current-year rows with a live balance are held at UNKNOWN. In Texas
law 2025 taxes were delinquent on 1 February 2026 and this file is dated
September — but the county has not said so in this product, and inferring it is
exactly what the rule forbids. It is the one open question to put to Cameron.

*Also not claimed:* **tax suit**. CAUSE NUMBER is set on 14,709 rows and
JUDGEMENT DATE is empty on all 336,881. Travis's own layout warns that a cause
number "does not guarantee suit has been or will be filed"; Cameron publishes
no statement either way, so those parcels stay DELINQUENT rather than
DELINQUENT_TAX_SUIT. Under-claiming, deliberately.

*New formats:* amounts are a **levy and a payment**, not a balance (BASETAX DUE
minus BASETAX PAID), and there is **no account-level total column at all** —
the account's balance is the sum of its unit rows. ADAMT 2-5 are zero on every
row; only ADAMT 1 is ever used (48,133 rows, $2,301,424.02). INSTALLMENT CODE
carries undocumented collection codes (AUC, BNK, DQI, LAW, NSF, RAC, QTR) and
none of them is mapped without the county's code list.

*Result:* 1,799,518 records parsed, 0 rejected, 249,350 excluded as not real
property, 74.85% attached, **11,272 parcels** carrying delinquency or a
deferral, 513,356 delinquent records, **$37,908,812.69** owed, base
$17,724,776.34, years 1988-2025. Every one of those figures was reproduced by
an independent script reading the same bytes.

## McLennan County — CONFIRMED_PORTAL (records request prepared)
The Tax Office page publishes **certified tax rolls as PDFs, 1991-2025**
(2007-2014 listed unavailable) and nothing else: no CSV, no export, no
delinquent roll. A certified tax roll is the appraisal roll as certified, not a
delinquency list. Delinquency is visible one account at a time through the ACT
`actweb` portal — the same vendor Bexar, Fort Bend and Galveston use. The
county's tax **sales** run through GovEase; a tax-sale list is the far tail of
delinquency, not countywide coverage.

## Smith County — RECORDS_REQUEST_REQUIRED
The Property Taxes page offers no bulk file of any kind. It links "Delinquent
Tax Sales" and "Sheriff Sale Auctions" — again the tail, not the population.
The tax office's own portal (`publictax.smith-county.com`) answers 403 to this
environment, so whether an account view shows a prior-year delinquent balance
is **unverified**, and the status is not promoted to CONFIRMED_PORTAL on that
assumption.

## Brazoria, Lubbock — BLOCKED (at our end, not theirs)
Every path under `www.brazoriacountytx.gov` returns **403 from an Akamai edge**
("Access Denied", reference 18.881c2117…), and both Lubbock County tax pages
return 403 as well. These are access controls and they are left alone — no
alternate user agent, no proxy, no retry loop — so **nothing is known about
what either county publishes** and nothing is claimed. Both sites are probably
fine from an ordinary browser, which makes these the cheapest counties to
re-run from a different network; Brazoria especially, as the largest
unresearched county in ACRE.

Brazoria's *appraisal district* is reachable and publishes a "ProTax Export"
and tax-roll supplements, but the CAD publishes the appraisal roll while the
county collects its own taxes — no delinquency there.

Paid aggregators advertise delinquent lists for both counties. A paid vendor is
not taken as a source for this layer.


---

# Round 3 — the ten-county queue, and the first real vendor families

Ten counties in order, with the discovery probe ranking each one first and a
person reading the actual pages afterwards. **Nothing in this round produced a
new bulk source**, and the reason is itself the finding: seven of the ten run
hosted account portals with no data product behind them, and the pattern is
predictable from the vendor rather than from the county.

## Ellis County — RECORDS_REQUEST_REQUIRED (the best outcome in the ten)
Ellis publishes a page literally titled **Delinquent Tax Roll**:

> "This roll provides delinquent information on properties collected by our
> office." … "The fee is $40.00, We cannot accept credit/debit cards for this
> transaction type."

with a DELINQUENT LIST REQUEST FORM as a PDF. That is a county naming the
record, its coverage and its price — exactly the condition under which a
records request is a considered move rather than a shot in the dark. Queue:
READY_TO_SEND, fee $40.00. Account search runs on ACT.

Unknown until the product is in hand: format, identifier, whether it separates
current-year from prior-year, whether it carries suit or deferral.

*The probe missed this page* — the link sits in a submenu that is not in the
crawled markup — which is the clearest single argument for why discovery ranks
and people confirm.

## Jefferson County — CONFIRMED_PORTAL
Whole Property Tax menu read: Payment Options, Hotel Occupancy, Vehicle
Inventory, Tax Certificates, Delinquent Tax **Sale**, Tax Rates PDF, FAQ,
Property Resources, Rate Worksheets. No data file of any kind. Account search
is ACT.

## Kaufman, Parker — RECORDS_REQUEST_REQUIRED
Kaufman: ten pages read, ACT portal, tax sales, rate information, nothing
else. Parker: the collector hosts no roll at all and refers property questions
to the appraisal district — a CAD publishes the appraisal roll, not the
collector's delinquency, so that redirection is not a source.

## Johnson County — RECORDS_REQUEST_REQUIRED, and the thread that led somewhere
Johnson's whole site is a hosted product: `/search`, `/links-en-us`,
`/TaxEstimator`, `/faq`, `/Locations-Hours`, `/Login`. No data, no reports, no
records wording. **But that URL shape is the same one Smith County runs**
(`publictax.smith-county.com/truth-in-taxation-summary-en-us`), and the same
one Grayson, Comal and Bastrop run on `*.propertytaxpayments.net`. One county's
dead end identified a five-county family — see below.

## Webb County — RECORDS_REQUEST_REQUIRED
No bulk file. Account search and payment on **go2gov.net**, a vendor not seen
before here. Worth noting for the request: Webb runs a GovQA open-records
portal, so the PIA route is a web form rather than a letter.

## Nueces, Liberty, Grayson, Guadalupe — BLOCKED, at our end
Every one of these refused this environment on the collector's own pages —
403s from Nueces and Liberty, 403 from the whole `propertytaxpayments.net`
platform that Grayson's tax office runs on, 404/connection-reset on
Guadalupe's tax section. Reachable pages carried only tax-RATE material.

**Nothing is claimed about what any of them publishes, and no records request
is prepared for any of them.** Asking an office for records it may already
publish spends a public servant's time on our network problem. These four plus
Brazoria and Lubbock are the cheapest counties in the programme to finish from
a different network.

# Vendor families: the actual scaling result

## EZ-TAX (CONFIRMED, verified on Cameron)
The layout workbook's only sheet is named "EZ-TAX 3.6" — the product naming
itself. Signatures: a `WKLDEL*.TXT` member, twenty repeating ENTITY blocks, a
`Txtrwt5000_<date>` summary with DELDUE and CURDUE columns.

**The open lead worth more than any single new county:** Travis County's own
reports page says *"On May 13, 2024 we changed our file layout for Current and
Prior Year Delinquent Tax Reports"* — the same product name Cameron uses — and
a ~198 MB zipped file of that name is described there. ACRE currently ingests
Travis from an 8,258-row **account-level** CSV. If that larger file is EZ-TAX,
Travis gains per-taxing-unit and per-year detail it does not have today, on a
county already at a 90.5% match rate. Verify the layout document first, then
the bytes.

## AM/AR receivable family (PROBABLE; verified on Collin)
Tarrant, Collin and Denton ship byte-identical four-member zips — Master,
Receivable, Statistic, TaxUnit — with a 224-byte receivable record, an
`01/01/9999` null date and MMDDYYYY dates. Denton is the only one that names
the members: AM/AR is the **attorney (delinquent)** set, MM/MR the mortgage
full roll. No county names the software, so the family is keyed on its file
signature rather than a vendor name nobody publishes. Bell is assumed only.

Tarrant and Denton are blocked on an identifier crosswalk, not on parsing.
**~1.2M ACRE parcels sit behind that one unsolved join** — still the highest-
value single unblock in the programme.

## ACT (acttax.com) — seven counties, and a warning rather than a lead
Bexar, Fort Bend, Galveston, McLennan, Jefferson, Ellis, Kaufman. Not one of
them publishes bulk delinquency. That consistency is the finding: an ACT
fingerprint should route a county straight to the records-request queue
instead of to another hour of browsing. The one open question — does an ACT
account view label PRIOR-YEAR delinquency? — belongs to the vendor and covers
all seven at once.

## propertytaxpayments.net (PROBABLE) — five counties and one shared blocker
Smith, Johnson, Grayson, Comal, Bastrop. Signature: `-en-us` content routes
and a `/TaxEstimator` path, on a `<county>.propertytaxpayments.net` subdomain
or behind the county's own domain.

**Every `*.propertytaxpayments.net` host answers 403 to this environment,
while the same product behind a county's own domain reads fine.** An unknown
number of Texas counties will therefore read as BLOCKED from here for one
shared reason. Whoever runs the next sweep from an ordinary network should do
this family first: it is one access problem, not N county problems. Comal is
the county to test it on — its tax office publishes a page literally named
`DelinquentTaxRoll.html` that has never been read.

## Recorded so they are never chased again
**Truth-in-Taxation** sites (`*.truthintaxes.com`) publish RATES under Tax Code
26.17 and carry no delinquency. **GovEase** is a tax-SALE auction platform.
**go2gov** is an account portal. A hit on any of these should *lower* a
county's discovery rank, not raise it — and Parker's "Tyler" hit turned out to
be a **jury management** portal, which is why the Tyler fingerprint no longer
matches bare `tylerapp.com`.

---

# Round 4 — the probe was the bottleneck, and Tarrant came unblocked

## The finding that invalidated most of Round 3's sweep
Thirty-six of 91 probed counties landed in the review queue saying *"the tax
office's own section was never reached"*. That reads as a fact about
small-county websites. It was a fact about the probe: its follow pattern
required the literal phrases "tax office" or "property tax" and therefore
never followed **"Tax Assessor-Collector"** — the office's name in statute and
the most prominent link on a Texas county home page — while "Open Records
Request" and "Annual Financial Reports" both matched.

Two further defects compounded it. The crawl put followed links at the FRONT
of the queue in page order, making it depth-first in reverse: Hood County spent
its whole budget in the clerk's menu. And only one host counted as "ours", so
links found on the appraisal district — the fallback that exists *because* a
small county's tax office often lives there — were classed as external.

Measured on counties that had failed:

| county | pages before | pages after | tax pages after |
|---|---|---|---|
| Leon | 1 | 12 | 3 (15 candidate files) |
| Midland | 1 | 13 | 3 (35 files, DISCOVERY_HIGH) |
| Kerr | 1 | 7 | 2 |
| San Jacinto | 0 | 5 | 1 |
| Hood | 3 | 3 | 0 → 2 |

Across the re-run sweep the share of counties reaching at least one page about
property tax went from **46% to 87%**.

**Every lead the old probe produced without reaching a tax page was deleted.**
A lead from a probe that could not find the tax office says nothing about the
county, and keeping it would have bought coverage with rows that mean nothing.

## The ACT hunt: a bounded negative, then a much bigger board
All seven ACT portal counties were deep-crawled for a `trwfile` — 202 pages,
every href and every file-shaped string in page source. **Zero hits.** Four hit
the page budget, so the absence is bounded, not proven. Angelina's file was
linked, which is the only reason a crawl ever found one; a county that produces
the export without linking it is invisible to this method by construction.

Then the repaired probe fingerprinted ACT on **seventeen more counties** the
old one never reached: Aransas, Cass, Duval, Ector, Goliad, Gregg, Kleberg,
McMullen, Navarro, Refugio, San Patricio, Starr, Upshur, Val Verde, Victoria,
Waller, Wise. The `act_trw` lead now covers **twenty-four** counties. All are
fingerprint-only.

## The family nobody has characterised yet
Across 206 probed counties the fingerprint counts are:

    bis 103 · truth_in_taxation 84 · custom_arcgis 37 · certified_payments 27
    act 17 · propertytaxpayments 16 · southwest_data 9 · harris_govern 5
    true_automation 5 · tyler 5 · go2gov 4

**BIS was not a lever. It was the largest false positive in the registry, and
this paragraph originally said the opposite.**

Written first as "the largest single lever in the programme ... bigger than the
ACT trwfile lead, because it is four times as many counties". Then the URLs
were actually looked at. All 106 counties link the same bare host, with no
county-specific path, and the link text says what it is:

> © 2024 Copyright Bandera CAD - Official Site - **Web Design By: BIS Consultants**

BIS Consultants is a web design firm. Every hit was a footer credit on an
appraisal district's website and said nothing whatever about who runs the
county's tax system. Zero counties matched the `bistax` half of the pattern.
The fingerprint is now `bistax` alone, the hint has been stripped from all 106
leads, and the eight counties whose registry vendor had been set to `bis` on
the strength of it have had that removed.

This is the Parker-jury-portal error again — a fingerprint matching something
that merely shares a vendor's name — at one hundred and six counties instead of
one. The lesson worth keeping is not "check BIS": it is that **a fingerprint
that fires on a footer is worse than no fingerprint**, because it manufactures
a pattern across a hundred counties and invites exactly the reasoning above.
Any hint appearing on a large fraction of counties should be read as evidence
that the pattern is wrong, not that a giant has been found.

## Travis: the rule could not read the footnote
Travis's open-data CSV has 8,258 accounts, every one with a positive
`Delinquent Total`, so `positive_delinquent_total` called every one delinquent.
But 4,606 of them — $27,359,447.75, median $2,439.93, max $1,658,028.55 — set
`1st Year Delinquent` to `0000` or blank, and the county's own layout says that
means *fees only (no taxes)* **or** *paid off in the previous 24 hours*.
Opposite readings, undistinguished in the file. They are UNKNOWN now. Travis
parcels carrying a claim: **3,295**. Only 6.1% of rows carry a cause number, so
this is not a suit list — it is a delinquent file whose majority is unreadable.

## Tarrant: unblocked, and the first county we can check
The crosswalk the architecture doc has demanded since this layer began is
built. Master.dat's map number, block and lot (1-based 169/177/182)
reconstruct StratMap's parcel id. **641,476 accounts → 622,849 parcels, 90.29%
of ACRE's Tarrant total**, with ZERO records where two spellings of the key
named two different parcels.

Three facts about the file worth carrying forward:

- **It reconciles.** Summing Amount Due over all 13,812,647 receivables gives
  $161,353,265.52 against the $161,346,527.72 Tarrant publishes in its own
  `Stats.txt` — 0.004% apart, and the record count matches exactly. This is the
  first county whose total can be checked against a number the county itself
  published.
- **Tax years run back to 1939 — and the parser was quietly refusing them.**
  47 receivables for 1939-1949, each with a balance and a delinquency date of
  1 February the following year (1939 levied, 02/01/1940 delinquent, $5.60 still
  owed). That is the shape of a real receivable, not a misread column. But
  `MIN_TAX_YEAR` was **1950**, and its own comment gave the reason: the floor
  was set when Dallas's 1974 was the oldest year anybody had seen, and "1950
  still does that". Tarrant is the counter-example. The rows still became
  DELINQUENT — the rule reads the delinquency date, not the year — but each
  lost its tax year, so a parcel's `oldest_delinquent_year` could come out a
  decade wrong. Floor lowered to 1900, which still refuses every shape a
  not-a-year column actually takes (`0701` from a date, `1234`, `9999`, and any
  two-digit year). Dallas and Cameron re-folded and PASSED unchanged.
- **96,397 records are not Tarrant property.** Tarrant collects for slices of
  Denton, Ellis, Johnson, Parker and Wise and stamps each with an Overlap
  County Code. Excluded by design.

Its layout PDF says "Record Size: 233" and is stale; the field table in the
same document runs to position 267 and is correct. The table was trusted, the
header was not — and the first run still failed QA on a wrong record length,
which is the QA layer working.

## Two harness bugs that would have hidden failures for ever
`DELINQUENT_RULES` was a list nothing enforced, so a mistyped rule name fell
through every branch and produced a run with zero delinquent records and no
error. And `regress.py --update` pointed at a non-streaming county rejected all
8,259 lines and wrote a fixture pinning **zero records, zero parcels** — a
golden file recording the harness's own failure, which would have passed on
every future run. Both refuse now. A fixture that pins a bug is worse than no
fixture.

# Round 5 — the sweep's own output, read properly

The statewide sweep left 145 counties NOT_RESEARCHED and 127 of them sitting
in a queue that said *a person must read these files*. Reading 1,338 candidate
filenames by hand is not research; most of those files say what they are.

## An appraisal roll is not a delinquency source, and the districts say so

1,232 of the 1,338 candidates carry the word "certified" and 878 carry
"appraisal". They are appraisal-district **value rolls** — what property is
worth, never what is owed and unpaid. `filekind.py` places a file from what the
county calls it, and only where the name is unambiguous: **DELINQUENT wins over
every other kind**, a delinquency signal counts wherever it appears including
the directory path, and anything unplaceable comes back UNKNOWN and keeps its
county in the queue. Calling an appraisal roll "not delinquency" is safe
because the district titled it; calling an unrecognised file "not delinquency"
would be a guess.

That closed **69 counties** with evidence naming the files examined and what
each was identified as, four real URLs per kind. Researched 109 → 178, of ACRE's
parcels 77.4% → 87.5%. Machine-readable coverage did not move, and should not
have: these are counties that publish nothing in bulk, which is a finding.

## Two defects in it, both of which had already changed county outcomes

Found by checking the classifier's output against the counties' own pages
rather than against itself.

* **A directory was dismissing files.** Vendor download endpoints put the real
  filename in a query parameter and a verb in the path —
  `/Forms/ZipFileDownload?fileName=2026+Certified+Values.zip`. Matching the
  whole URL let `/Forms/` satisfy the administrative pattern's "form", so 13
  files it genuinely could not place came back as *administrative material* and
  **closed three counties that should have stayed open**. Dismissal now reads
  only the file's own name and the county's own link text.
* **Every word boundary was a `+`.** Those names arrive URL-encoded, so a
  plainly titled "2025 Certified Appraisal Roll" was unplaceable unless the
  link text happened to repeat it.

And a category error: a **levy or tax roll is the collector's product** and was
sitting in the pattern that dismisses a county. Moved in with the
collection-transfer exports, which never close a county — they open one. That
move surfaced Midland's `2026-MIDLAND-CERTIFIED-COLLECTORS-3.zip`, Callahan's
`2025-CALLAHAN-TAXROLL`, Morris's `Morris CAD 2025 Tax Roll.csv` and Ector's
`ORIGINAL_TAX_AMOUNTS`.

## Callahan: a real collector's roll that is still not a delinquency source

Callahan CAD publishes a "Tax Roll" for 2020 through 2025. The 2025 archive was
downloaded and opened: **four PDFs, 32 MB, and no data file at all**. The
per-account pages carry a DLQ DATE per taxing unit, so this genuinely is the
collector's roll rather than an appraisal roll — and it is still not
delinquency. The summary report, printed 2026-03-10, gives its own columns as
TAX, PAID, BALANCE, P&I, ATTY FEE, TOTAL DUE, and every one of the eleven
taxing units shows **PAID 0.00 with BALANCE equal to TAX** — 70,925 property
units, $33,211,951.38 levied, $33,211,951.38 outstanding.

That is the roll **as certified**, not a collections position. Reading those
balances as delinquency would infer debt from an unpaid bill, which is the one
thing this programme never does. RECORDS_REQUEST_REQUIRED, and a strong one:
the county's own filenames carry its collections-system report codes
(A01–A04), so the electronic form exists and only the printout is published.

## The sweep was throwing away the counties' own words

The probe collected candidates two ways. Links it could render arrived with the
county's description attached; the rest were scraped out of page source as bare
hrefs and stored with the placeholder *"(from page source, not a rendered
link)"*. All that survived those was a filename.
`2025-Gaines-Real-Certified.zip` cannot be placed from its name. The sentence
Gaines wrote beside it — *2025 Certified Appraisal Roll – Real Property Data
Export Files* — places it instantly.

`relabel.py` re-reads only pages already fetched, parses them with an HTML
parser instead of a regex, and attaches each link's real anchor text. It never
invents one: an anchor holding only an image yields nothing and that file stays
unplaceable. Gaines, Delta, Garza, Camp, Andrews, Bandera, Hardin, Gray,
Bastrop, Orange, Scurry and Matagorda were all in the review queue over files
their own pages describe in full.

## Eighteen ACT counties were closed by a link crawl, which is a different finding

Dallas, Angelina and Ector publish the **same 534-byte ACT product** from three
unrelated directories under three unrelated names:

    Dallas    /Assets/uploads/docs/tax/trw/trwfile.752039.zip
    Angelina  /files/pdf/tax/Delinquent/trwfile.110125.zip
    Ector     /downloads/ubf/UNPAID_BALANCE_FILE_2026-08-20-8202026.ZIP

A link-following crawler finds these only where a page happens to link them.
`acthunt.py` instead asks for landing pages **by name**, in the small stable
vocabulary counties use for bulk data, and for directories by name, taken from
those three observed publishers — many county servers still return an index
listing, which names every file in the directory including the ones nothing
links. It guesses no filenames, touches no access control, and records a 401,
403 or login page and leaves it alone. A hit is a lead; the bytes still decide.

Validated against the counties whose answers are already held:

* **Ector** — found the published unpaid-balance file **plus four more the
  statewide sweep never saw**, in a directory no page links
  (`UNPAIDBALANCE-REAL_BPP`, `-MINERAL`, `_PI_RE-BPP`, `_MIN_PAI`).
* **Dallas** — 72 paths requested, `trwfile.752039.zip` (276,761,043 bytes)
  and a sample file recovered from the landing page asked for by name.

That validation also caught a silent no-op. Dallas and Angelina were researched
before the statewide sweep and are not in the leads file, so the hunter had no
host to ask and reported *0 paths requested, 0 candidate files* — **for the two
counties whose files are in our hands**. An empty result reads exactly like "we
looked and there is nothing". It raises `NoHosts` now and falls back to the
official URLs the registry already holds. This is the fourth time in this
programme that a component's failure mode was to return a confident nothing;
each one is now an explicit refusal.

## The delinquent roll is a statutory duty, not a courtesy

Searched the web rather than only crawling counties, which turned up a claim
worth checking, and checked it against the Legislature's own text
(`tcss.legis.texas.gov/resources/TX/htm/TX.33.htm`, read 2026-09-11):

> **Sec. 33.03. DELINQUENT TAX ROLL.** (a) Each year the collector for each
> taxing unit shall prepare a current and a cumulative delinquent tax roll for
> the taxing unit.
>
> (b) The collector for a taxing unit shall indicate on each delinquent tax
> roll for the taxing unit that a delinquent tax included on the roll is
> deferred or abated under Section 33.06 or 33.065, if applicable.

Subsection (b) is new — S.B. 539, 88th Legislature, effective 1 January 2024.

Every county at RECORDS_REQUEST_REQUIRED is therefore a county where the record
EXISTS and is unpublished, not one where its existence is in question. The
request letter now quotes 33.03 directly, which forecloses the cheapest refusal
available to an office that does not want to look.

And (b) is a semantic gift: the deferral the roll must indicate is the
elderly / disabled / disabled-veteran homestead deferral under 33.06 and the
appreciating-homestead deferral under 33.065 — precisely the DELINQUENT versus
DEFERRED line this project already draws, and precisely what ACT's `DEFERRAL 'D'`
and True Automation's `deferral_begin`/`deferral_end` carry. A roll for 2024 or
later should have that flag.

## A search result is a lead, not a finding

The same search asserted that Hood CAD publishes a "Prior Year Delinquent Tax
Roll". Hood is recorded RECORDS_REQUEST_REQUIRED, so if true that status was
wrong and had to be fixed. Fetched `hoodcad.net/data-downloads/` and read its
links: two files, "Certified Appraisal Roll Download as 10/0/2026" and
"Certified Appraisal Roll Download as of 10/30/2025". No delinquent roll, no
prior-year delinquent roll, no data page offering one. The claim came from a
commercial list-broker's blog post, not from Hood. **The status stands.**

Worth stating plainly because the temptation ran the other way: a third-party
page saying a county publishes something is not evidence that it does, and
would have produced a CONFIRMED_DOWNLOAD backed by nothing.

# Round 6 — the last fifteen, read one at a time

Fifteen counties were still NOT_RESEARCHED. Each one was held there by
something specific, and the point of this round was to find out what, rather
than to lower a threshold until they passed.

## A mailing address closed twenty-two files

Lipscomb publishes twenty-two truth-in-taxation rate worksheets, one per taxing
unit, under a page banner reading "ALL PUBLIC INFORMATION REQUESTS SHOULD BE
SUBMITTED TO OUR COUNTY TAX ASSESSOR-COLLECTOR BY MAIL OR EMAILED". The word
`collector` in that banner matched the collector-product pattern, so every one
of the twenty-two came back as a collector file and the county sat in the
review queue on the strength of a mailing address.

Two rules came out of it, and both are general:

**An officer's title is not a description of a file.** `assessor-collector` is
the statutory name of the office. The collector's PRODUCT still matches —
Midland's `2023-COLLECTOR-FILE.zip` and `CERTIFIED-COLLECTORS-3.zip` have no
"assessor" in front of them — and so does a genuine collection export. King
County turned up the same error in a second shape: "2024 Adopted Tax Rates with
Collector Information" is a rate sheet listing each unit's collector's phone
number.

**A taxing unit's name is not a description either.** "2023 Tax Rate
Calculation Worksheet - Farm Market Road" and "- North Plains Water District"
were being read as mapping layers, off "Road" and "Water District", while the
words that say what the file IS sat in front of the dash. A label shaped
`<what it is> - <whose it is>` describes on the left and names on the right, so
the description is now read on its own first. A head that says nothing ("2024 -
Certified Appraisal Roll") places nothing and the whole label is read as
before, and delinquency is settled ahead of all of it, so none of this can
dismiss a delinquency signal.

A third, smaller one: `form` was matching inside "INFORMATION", which is how
Loving's and Wilbarger's "Location Code Jurisdiction Information" — the table
of taxing-unit codes — was being dismissed. It is now dismissed for being a
taxing-unit code table, which is a reason.

## The endpoints, opened

Three counties statewide carry a live endpoint, and all three were in the
fifteen. An endpoint is a query surface, so no filename test can characterise
it and `classify` refuses to. These were opened.

**Nacogdoches** links one Experience Builder "Parcel Map" four times. Its
configuration names two layers; its organisation
(`services9.arcgis.com/hmAqtTW1a9v8J2zg`) publishes exactly three services —
Public_Parcels, TMProp, Boundary_dissolve — and the complete field list of every
layer in them was read. Parcel id, property type, longitude, latitude, geometry
and edit tracking. No tax, levy, balance, payment, suit or delinquency field
anywhere.

**Runnels** links one web map holding Abstracts, Runnels Roads and
Runnels_Parcels, on an organisation publishing those three services and nothing
else. The parcel layer's columns are the truncated shapefile export names
`SW_dbo_bas` through `SW_dbo__22` — unlabelled appraisal-database columns, none
identifiable as a balance, and no tax layer in the organisation at all.

**Brown**'s "online mapping page" is a parcel viewer whose own query string
selects `Brown.DBO.Parcels.prop_id`. Its ArcGIS item refuses anonymous requests
— GWM_0003, "You do not have permissions to access this resource" — and the
organisation reports itself private. That refusal was left alone. What can be
said is what the county says it is, which is a map of parcels.

## Four files that had to be opened to be named

**Andrews** published `Andrews.zip` with no link text at all. 14 MB, and it is
the district's GIS package: Abstracts, City_Limits, Lot_Lines, Ownership,
Parcels, Streets, Subdivisions, a file geodatabase, and `_TableAccounts.csv`
whose `schema.ini` declares 39 columns — identity, legal, situs, mailing,
acreage, land_val, imprv_val, market, deed volume and page. No levy, payment,
balance, penalty, suit or delinquency column.

**Dallam**'s `order.txt` is 495 bytes, last modified 11 June 2000, and is a
form-to-mail email template of placeholder tokens. Web plumbing.

**La Salle**'s "2024 LSC Mineral Statements" is 80 MB; its index was read by
range request rather than downloading it, and holds three PDFs named
"2024 Mineral Statements - 46682-50363", "- 50364-53976" and "- 53977-end".
The printed statement run for mineral accounts, split by account number. Bills
as mailed, not balances owed, and not real property.

**Hockley, Stephens and Nolan** publish runs of files labelled only with a
month name. One workbook from each was opened and read: they are the county
government's own utility bills — TXU, Xcel, Atmos, Reliant, for the courthouse,
jail, precinct barns and the airport — the local-government energy reporting.
Nothing to do with property tax.

## The foreclosure tail needed its own name

Morris publishes "Tax Sale - August 4, 2026"; San Saba six sale notices;
Throckmorton a notice of resale. San Saba's were being read as APPRAISAL,
because `Notice_of_Sale_.pdf` matched that pattern's "notices", and Morris'
could not be placed at all. None of the three was named right.

A sale list IS delinquency — it is the small end of it that reached judgment and
sale — and it is never countywide coverage. Calling it DELINQUENT would promise
a roll that it is not; letting it fall through dismisses it wrongly. It now has
its own kind, and a county whose only delinquency material is a sale notice gets
its own resolution saying exactly that. `struck-off` moved there too: struck-off
inventory is what the taxing units took at sale, not a countywide roll.

## Morris: a real collector's roll, published openly, with no delinquency in it

Morris CAD's Data Records page has a section its own heading calls "Tax Rolls",
holding `Morris CAD 2025 Tax Roll.csv`. It is 52 MB and it is the collector's
roll, not the appraisal district's: 58,655 rows, one per account per taxing
unit, 16 units, carrying `Tax_Rate` and `Jurisdiction` per unit, `Tax_Amount`
(levied), `Tax_Due` (outstanding), `Penalty`, `Additional_Penalty`, `Discount`
and a month-by-month penalty-and-interest schedule `Oct_PI` … `Jun_PI`.

Its schema is delinquency-capable, which is why it is worth recording:
`Delinquent_Start_Date`, `Delinquent_Work_Month_Adj`/`_Year_Adj`, `Has_Suit`,
`Suit_Code`, `Suit_Number`, `Has_Bankruptcy`, `Has_Judgement`,
`Is_Tax_Deferred` with deferral begin and end dates — which is exactly the
marking Tax Code 33.03(b) requires on a delinquent roll — plus `Is_Ag_Rollback`
and `ARB_Penalty_Amount`.

**And in the published snapshot it carries no delinquency.** Measured across
all 58,655 rows: tax year 2025 only; `Dpi_Year` 2025 and `Dpi_Month` 10;
`Delinquent_Start_Date` empty on every row; `Has_Suit` False and `Suit_Code`
empty on every row; `Is_Tax_Deferred` true on seven. `Tax_Amount` is positive on
49,167 rows totalling $16,949,212.20, and `Tax_Due` is positive on 45,988
totalling $16,268,963.62 — **96.0% of the levy still outstanding.**

A roll with 96% of the levy unpaid and the delinquency date unset everywhere is
a capture taken at billing, in October, months before the February 1 delinquency
date. Every unpaid line in it is a current bill. Reading `Tax_Due` as debt would
be the exact error this project refuses: inferring delinquency from an unpaid
bill.

So Morris is PARTIAL, not CONFIRMED_DOWNLOAD. But the finding is better than a
negative, because it names a cheap and checkable next action that is not a
records request: ask for **the same export refreshed after February 1**. The
file is already machine-readable, already published openly, and already has the
columns. Only its capture date is wrong.

## Is Morris alone? Forty-five counties, 5,440 files, one roll

Morris sits on a CAD web platform shared by 45 counties, all serving files
through `/Forms/ExcelDownload?subPath=Data Records`. If one of them publishes
the collector's roll, the others might.

Each county's own Data Records listing was read — the page, its anchors, and
the `title-sub` section headings that are the district's own words for each
group. The link crawl had reached about 200 files across these counties; the
listings hold **5,440**. Every one was classified.

The answer is that **Morris is the only one of the 45 publishing a
machine-readable collector roll**. Lynn's "2021 Tax Roll" and Morris' own 2024
are PDF taxroll books; Jones publishes a "Tax Levy" PDF — those belong to
`printed_taxroll_pdf`, already recorded as a negative family. Everything else is
appraisal rolls, rate worksheets, statutory publications, audits, cap-rate
notices and maps.

That is worth as much as the positive. Forty-four counties on a platform that
demonstrably CAN serve the roll do not serve it, and the request log makes that
checkable rather than asserted. No county may be given the new family on the
strength of the platform: the platform is a website vendor and the roll is a
collections-system export.

## Three counties that were never dead

Fisher, Motley and Haskell had all read zero pages, which is the correct outcome
for requests that never landed and exactly why they stayed NOT_RESEARCHED. Asked
again, all three answer: `fishercounty.org` and `fishercad.org` both serve,
`co.motley.tx.us` serves, and Haskell's county site serves at
`haskellcountytx.org`, which redirects to a `.gov`. Only `haskellcad.com` — the
host the Comptroller directory names — is down, answering 503 or nothing.

The lesson is the threshold's, not the counties': a county whose host did not
answer has told us about the network. The fix is to ask again, from every host
that answers, and never to lower the bar so that silence counts as a search.

## Thirteen invalid values nothing was failing on

Running the registry's own validator at the end of this round returned **13
problems across five counties** — every one of them written by hand in earlier
rounds, and none of them ever reported, because nothing ran `validate` and
failed on it. `DOWNLOAD` where the word is `BULK_DOWNLOAD`; and invented words
— `LEVY_ONLY`, `SALE_TAIL_ONLY`, `CURRENT_YEAR_ONLY`,
`COUNTY_LABELLED_DELINQUENT`, `PRIOR_AND_CURRENT`, `NOT_IN_FILE`.

The quality block exists so counties can be **compared**. A county carrying a
word no other county can carry is not comparable, and the silence about it was
the actual defect. Most of the invented words were saying something the
vocabulary already said: `NOT_IN_FILE` is `NONE_IN_SOURCE` word for word;
`COUNTY_LABELLED_DELINQUENT` is the *reason* for confidence, not its level;
`PRIOR_AND_CURRENT` is what `INCLUDED_COUNTY_ASSERTS` means.

One of them named something the vocabulary genuinely lacked, and it is now a
word: **`SOURCE_IS_LEVY_ONLY`** — the source is the roll *as billed* and carries
no collections position at all. That is the counterpart of
`SOURCE_IS_DELINQUENT_ONLY`, and it is exactly what Callahan's and Montague's
printed rolls (PAID 0.00, BALANCE = TAX) and Morris' CSV (96% of the levy
outstanding, delinquency date unset on every row) are. Saying so is not the same
as saying UNKNOWN.

`access_status` was also being used loosely. It now means one thing: **a route
to a machine-readable bulk file.** A county publishing only PDFs has no such
route, whatever else it prints, so Callahan, Montague, Gaines and Titus are
`NONE_FOUND` and Kendall and Morris are `BULK_DOWNLOAD`.

The suite now asserts the committed registry validates clean, so the next
hand-written county fails loudly instead of sitting there.

# 254 of 254

| | Counties | Share | ACRE parcels | Share |
|---|---:|---:|---:|---:|
| **Researched** | 254 / 254 | **100.0%** | 12,122,481 | **100.0%** |
| Machine-readable | 14 | 5.5% | 3,439,838 | 28.4% |
| Ingesting here today | 6 | 2.4% | 2,381,461 | 19.6% |

**NOT_RESEARCHED: 0.**

By status: 225 RECORDS_REQUEST_REQUIRED, 8 CONFIRMED_DOWNLOAD, 6
CONFIRMED_AUTOMATED, 6 PARTIAL, 6 BLOCKED, 3 CONFIRMED_PORTAL. 233 request
templates are generated and none is sent — 228 READY_TO_SEND, 3
NEEDS_MORE_RESEARCH, 2 DO_NOT_REQUEST_YET.

The two numbers are deliberately far apart and neither is the other. Texas is
fully researched. Texas is 5.5% machine-readable. The second number is what the
228 requests are for, and the first is what makes it honest to say so.

# Four of the six BLOCKED counties were never blocked

The rule on a refusal is right and stays: a host that says 403 is left alone,
and nothing about the county is claimed from it. What that rule does not settle
is whether the refusal is **permanent**. Fisher, Motley and Haskell had all read
zero pages on the first sweep and all three answer now. So the same question was
put to the six BLOCKED counties — once more each, from the same environment,
with no headers, cookies or tricks.

Four of them answer.

**Brazoria**'s tax office pages, previously an Akamai `Access Denied`, now read:
22 pages, all 22 about property tax. **Lubbock**'s Tax Assessor-Collector and
Property Tax Collections pages both return 200 where both were 403. **Nueces**'
tax assessor-collector section reads, 22 pages. **Guadalupe** was never blocked
at all in the way recorded — its `/tax/` paths return **404**, not 403, which is
a different finding: the section does not exist at those addresses, and the
county's readable pages carry the tax material instead.

**Grayson and Liberty still refuse**, on the same paths, and are left exactly as
they were. Two BLOCKED counties, not six.

## Comal's 503 was a house move

Comal was recorded PARTIAL on the strength of a page its own site index titled
"Delinquent Tax List", which returned HTTP 503 with no content. It was not down.
The county's site has **moved** from `co.comal.tx.us` to `comalcounty.gov`, and
the old path now redirects to the home page. Its site map lists the page at
`/373/Delinquent-Tax-Roll`, and that page says, in full:

> The Delinquent Tax Roll is available for $40, paid to Comal County, in person
> or requested online.

So the roll exists, the county says so publicly, and it is not a free download.
Comal stays PARTIAL and its evidence now records that instead of a 503. The PIA
request is still the route and a charge should be expected — Government Code
552.261 permits one. **Nothing was paid and no form was submitted.**

## ProTax is not a tax product

Brazoria's appraisal district publishes `Protax_07242026.zip`, 271,567,371
bytes. The name reads like a collections system, which is exactly why it needed
opening rather than assuming.

Its index was read by HTTP range request rather than downloading a quarter of a
gigabyte: 26 pipe-delimited members, every one appraisal — appraisal notices,
ARB protest and letter history, BPP, building permits, comments, events,
improvements and improvement features, income, land, profile, property data,
protesters, four sales exports, shared property. No tax roll, levy, balance,
payment, penalty, suit or delinquency member.

And that is not inferred from the member names. The archive ships the vendor's
own **`ProTax Export File Layouts.pdf`**, 50,935 compressed bytes at a known
offset; it was extracted with one more range request and read. The words
*delinquent*, *balance due*, *amount due*, *penalty*, *suit*, *levy* and
*collect* do not appear in it once. The layouts are improvement class codes,
depreciation percentages, detail areas and unit prices.

Recorded as the `protax_cama_export` family, `is_a_delinquency_source: false`,
so the next county publishing a "ProTax" file costs nobody a second day. The
whole finding cost three range requests.

## Nueces runs ACT and does not publish the ACT file

Nueces' account lookup runs on `actweb.acttax.com` — the same vendor whose
`trwfile` delinquent export Dallas and Angelina publish and this project already
parses. So its servers were asked for the bulk paths by name: **37 requested, 36
answered by a live server, every one 404, no candidate file.** Brazoria's were
asked too (74 requested, 74 answered) and Lubbock's (74 requested, 74 answered),
with the same result.

That the vendor CAN produce a delinquent export is the strongest possible reason
to ask Nueces for one — and it is not evidence that Nueces publishes it. The
request for that county names the product.

| | before | after |
|---|---:|---:|
| BLOCKED | 6 | **2** |
| RECORDS_REQUEST_REQUIRED | 225 | 229 |
| Researched | 254 | 254 |

## Three counties' tax levies were sitting in the queue as fee estimates

The records-request tracker carries a `fee_estimate` per county, derived by
taking the first dollar amount in any of that county's evidence rows. Reading
the generated queue after this round:

| County | "fee estimate" | what it actually is |
|---|---|---|
| Callahan | $33,211,951.38 | the county's annual tax levy |
| Montague | $21,174,070.86 | the county's annual tax levy |
| Morris | $16,949,212.20 | the 2025 roll's billed total |
| El Paso | $73.20 | a real fee — "the DTR file costs $73.20" |
| Ellis | $40.00 | a real fee — "The fee is $40.00" |

Whoever worked that queue would have read a county's annual levy as the price
of a public-information request. And the pattern required cents, so it missed
the genuine whole-dollar ones — including Comal's "available for $40", the
clearest stated price in the state.

**A fee is a fee only when the county calls it one.** The amount now has to sit
beside a word that makes it a price — *fee, charge, cost, payable, available
for, per page* — and not beside one that makes it a tax total — *levy, levied,
outstanding, owed, balance, taxable, total*. Not the bare word "tax": every one
of these sentences is about the delinquent tax roll, so "tax" is always nearby,
and excluding on it threw out El Paso's and Comal's real ones.

Four fees remain in the tracker and each is a price a county states: Bexar $10
(the statutory written-statement fee), Comal $40, El Paso $73.20, Ellis $40.00.

### And a derived field has to be correctable

Re-deriving the three bad ones as "no fee" **left the wrong numbers in place**.
The tracker's upsert read an empty string as "no opinion, keep what is there" —
sensible protection for a person's own hand-entered figure, and it made the
derived field impossible to correct. `None` now means *not supplied, keep it*
and `""` means *the caller looked and there is no fee*. Both are tested.

This is the second time this round that a guard written for one good reason
turned out to prevent a correction. The other was a milestone assertion that
encoded partial coverage as an invariant. Both were found by running the thing
and reading the output rather than by re-reading the code.
