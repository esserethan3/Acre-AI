# Individual groundwater permits and actual pumping: what is held, what is published, what has to be asked

Priority 5 of the water programme: per-well and per-operator permits issued by
groundwater conservation districts, and the production actually reported
against them. Two rules govern everything on this page. **Permitted is not
pumped**, and the two never share a field. **A holder is never carried**: no
holder name, permit number or per-permit volume enters any store, memo, index,
tile or answer; a register enters as counts, sums and a size distribution.

## What is held, and what each thing answers

| | store | answers | does not answer |
|---|---|---|---|
| EAA permit register (aggregates) | `eaa_permits.json` | how much of the closed Edwards pool is **issued**, by county and use; the base/unrestricted irrigation split | who holds it; what was pumped |
| **EAA discharge report** (new) | `eaa_withdrawals.json` | what was **pumped** in the data year by county and class — measured irrigation / municipal / industrial, the Authority's estimates for wells that need not report, and springs kept apart; county series 1934→, use series 1955→ | any tract's share; what remains |
| TWDB entity pumpage | `entity_pumpage.json` | which surveyed entities reported pumping in a county, how concentrated, and — **now** — which of them are public water systems by TWDB's own SurveyNo↔PWS pairing | a permit, a right, or anything about an unpaired reporter |
| HGSD reported use by regulatory area | `subsidence.json` (`groundwater_use_mgd`) | reported groundwater use per regulatory area and year from the District's own service | permitted allocations — the District's Annual Groundwater Report states use, and says missing reports were *estimated from* allocations, but publishes no allocation table |
| District rules | `district_rules.yaml` | what each district permits, meters and requires reported (the *duties*) | any figure anyone reported under them |
| **Locator** (new) | `district_permit_registers.json` | whether each of the 101 authorities **publishes** a permit list or a production report on its own site, with the candidate URL | what any candidate contains |

### Issued beside pumped, from the same authority

The Authority's *Appendix C Hydrologic Data Reports* (Appendix C of its 2024
annual report; PDF created 2025-02-06; data year calendar 2023) is read from
its text layer by `build_eaa_withdrawals.py`. Three tables are taken — the
data-year county × class table, the county series since 1934 and the use
series since 1955 — and **reconciled before the store is written**: the
counties sum to the total row; the 2023 row of the county series agrees with
the data-year table to the thousand; and the use series equals the well total
*less the federal estimate it does not carry*, a difference measured rather
than assumed. Springflow (151,200 acre-feet in 2023) is the aquifer's own
discharge and is never counted as pumping.

The register clause on the water line now says, for Bexar:

> …of which this county holds 379,597 acre-feet across 779 permits (…). What
> was PUMPED here in 2023, by the Authority's own Hydrologic Data Report:
> 216,518 acre-feet from wells — measured irrigation 3,411, municipal 184,181,
> industrial 14,528, and 14,399 the Authority ESTIMATES for domestic,
> livestock, limited-pumping and federal wells that need not report — 57% of
> the 379,597 acre-feet the register authorises in this county today, a 2023
> discharge against a register read in 2026, not one year's
> permitted-versus-pumped. Since 1934 the county's total discharge (wells and
> springs) peaked at 371.0 thousand acre-feet in 1993; 2023 was 216.5 thousand
> against a ten-year median of 256.3 (…). A discharge is not a permit, not
> what remains, and not this parcel's share.

Uvalde reads 56 %, Guadalupe 64 %. Caldwell, inside the Authority with no row in
the report, gets no clause rather than a zero. The two years are named every
time because they are two years.

### A correction: the pairing that was already held

`entity_pumpage.json` said "no authoritative crosswalk is held" between the
survey's SurveyNo and a TCEQ PWS id, and the line refused the join. But
`build_pws_connections.py` had built exactly that pairing from TWDB rows
carrying both identifiers — one-to-one pairs only, conflicts published and
excluded, each formed id checked against the SDWIS inventory — and it pairs
**3,400 of 6,292 reporting entities (54 %) and 75 % of 2024 surveyed volume**.
The line now uses it: Harris County's largest reporter is named as a public
water system by PWS id (TX1010013, 22 % of the surveyed total), the paired
share of the county's volume is stated, and an unpaired reporter is called
unpaired, not "not a system". The store's meta was amended in place to say so
(no row changed); the test now proves every PWS id the line prints comes from
the pairing and never from a survey number.

## The locator: who publishes what (read 2026-09-22)

`fetch_district_permit_registers.py` read each authority's own site — home
page plus up to eight same-site pages whose link text names permits, wells,
production, reports or documents — and classified every link and embed by its
own words. Nothing was downloaded, opened, parsed or asked for.

| finding | districts | counties | meaning |
|---|---:|---:|---|
| PERMIT_LIST_PUBLISHED | 2 | 7 | a link named as a permit list, holders, permittees or permitted wells |
| BOTH_PUBLISHED | 7 | 35 | that and a production or annual report |
| PRODUCTION_REPORT_PUBLISHED | 28 | 115 | a production, pumpage, water-use or annual report — 158 documents across 30 districts |
| DATABASE_APP_ONLY | 6 | 51 | only a well/permit database or map viewer, which this crawl cannot read |
| REACHED_NO_PERMIT_RECORD | 32 | 119 | read within the budget; nothing named this way seen |
| SITE_REFUSED | 12 | 53 | the site declined this crawler (HGSD and Fort Bend among them — both serve a browser) |
| SITE_UNREACHABLE | 7 | 29 | this crawler could not reach it; not evidence about the district |
| NO_WEBSITE | 7 | 26 | no site on record |

The vocabulary was widened once after the sweep — "Blank Groundwater Production
Report" and a "Monthly Well Production Report" template are the district
*asking*, not telling — and the held candidates were re-judged under the new
words without a second crawl (`--reclassify`); four candidates were dropped and
Lower Trinity moved to REACHED_NO_PERMIT_RECORD. The store keeps the earlier
finding beside the new one.

**A candidate is not a record, and two were checked by hand to say so.**
Kinney County's "Permitted Production (AF)" page is five chart images —
annual production by permit and by well, monthly production — with no table,
no names and no download; it is production, published as pictures. Evergreen's
"Permitted Wells" page is FAQs and application forms. Both stay classified as
their names say, and the classification says of itself what it is.

### What the published production reports are

The 158 documents are mostly annual reports and monthly production summaries
as PDFs (Clearwater's FY annual reports run 17–29 MB; Bluebonnet posts a
monthly well production report; Post Oak Savannah and Panhandle post many).
They are *not read here*. Reading them is a per-district parser each, and the
retention rule applies to every one: what can be carried is the district
total, the total by use class and aquifer, and a size distribution — never a
permittee's figure.

## The import path, built before any register arrives

`import_district_permit_register.py --district NAME --file <csv|xlsx> --received DATE`
takes any district's list — downloaded from a site or received under a
records request — and writes `data/water/district_permit_registers/<slug>.json`.
Columns whose header names a holder, owner, permittee, applicant, address,
permit or well number, tract or location are **dropped by name before a value
is read**, and the dropped headers are listed in the store so the drop is
auditable. What survives: use class (the district's own spelling kept beside a
folded class), county, aquifer, status, and the permitted annual volume in
acre-feet (gallons and million-gallon units converted). The store carries
counts, sums, a size distribution and the largest permit's *share* — never its
volume, because a single volume would name its holder. It carries nothing
about actual production and says so.

## What has to be asked, and how

57 authorities (REACHED_NO_PERMIT_RECORD, SITE_REFUSED, SITE_UNREACHABLE,
NO_WEBSITE) have shown no published record this crawl could see. For them
`records_requests/water/district_permit_register_request_TEMPLATE.txt` asks,
under Chapter 552, for two *existing* records — the permit register with use,
county, aquifer, volume, status and term; and reported production for the last
five years at whatever level the district already summarises it — with the
charge estimate first and a link accepted as a complete answer. It is a
template: one copy per district, filled from the locator store, **and nothing
is sent by this project**. A refused or unreachable site is a limitation of
this crawler, so those districts are in the to-be-asked set only after a
person has looked at the site once.

## Retention, determined

Recorded 2026-09-21 against the EAA register and unchanged by anything found
since: a per-permit row — even stripped of its name and number — is a
quasi-identifier where the volume is distinctive, and a district's largest
municipal permit *is* the city. So per-permit attributes are not retained
beyond what the aggregates carry. A missing attribute in an aggregate store is
unknown, not withheld.

## Validated

`platform/etl/test_etl.py`, block *individual groundwater permits*: the
Authority's three tables reconcile; Bexar's classes sum and springs sit apart;
the clause states the pumped volume, the ratio and both years; Caldwell and
Travis get no clause; the register clause ends on the no-holder rule; the
classifier reads a holders list, an annual report, a form, a database and an
agenda each for what it is; every district in the locator store carries one
finding from the closed set and no PERMIT_LIST finding rests on an application
alone; the importer drops holder columns by name, none of their values reach
the store, gallons convert, and a list without a volume column is refused.
The entity-pumpage block now proves the pairing is used and every printed PWS
id comes from it.

## Not done

- Reading the 158 published production reports: a parser per district, none
  written; the district totals they carry are the next honest source of
  *pumped* figures outside the Edwards.
- The six database applications (Blanco-Pedernales, Comal Trinity, Hickory,
  High Plains, Middle Trinity, South Plains) may expose a feature service;
  none was probed.
- HGSD's permitted allocations by regulatory area: the Annual Groundwater
  Report states use only; the District's permit list is behind a viewer the
  crawler could not read.
