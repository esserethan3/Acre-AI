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
| PERMIT_LIST_PUBLISHED | 2 | 4 | a link named as a permit list, holders, permittees or permitted wells |
| BOTH_PUBLISHED | 5 | 15 | that and a production or annual report |
| PRODUCTION_REPORT_PUBLISHED | 30 | 64 | a production, pumpage, water-use or annual report: 158 documents |
| DATABASE_APP_ONLY | 6 | 29 | only a well/permit database or map viewer, which this crawl cannot read |
| REACHED_NO_PERMIT_RECORD | 32 | 56 | read within the budget; nothing named this way seen |
| SITE_REFUSED | 12 | 20 | the site declined this crawler (HGSD and Fort Bend among them, which both serve a browser) |
| SITE_UNREACHABLE | 7 | 12 | this crawler could not reach it; not evidence about the district |
| NO_WEBSITE | 7 | 7 | no site on record |

The 158 documents are those of 30 districts, three of the BOTH_PUBLISHED ones among them. The table is the
store's as re-judged on 2026-12-13. Two things moved it from the look's first count. Calhoun
County GCD and Texana GCD were BOTH_PUBLISHED on one link each, a page of one permit holder's reporting linked by
the holder's name. A holder's name is never carried and one holder's page is no list of permits, so such a link is
now counted on the district's record and not kept, and both districts are PRODUCTION_REPORT_PUBLISHED. And the
counties are each record's as restamped from TCEQ's boundary layer on 2026-11-10, which the store's own count had
not followed: 440 county entries are 207 (`platform/docs/oilfield-water.md`, "A commenter's name in the rules
stores since September").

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
They were read the next day — every candidate opened, six districts' figures
made datasets — under the section *Production reports, read* below; the
retention rule applied to every one: what is carried is the district total
and the totals by use class and aquifer the source itself prints — never a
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
counts, sums and a size distribution. Since 2026-11-11 a sum is carried only
over three permits or more, the median is a size bin, and no permit's share
is stated (*Three registers through the importer*, below). It carries nothing
about actual production beyond the sum of a used or metered column, kept
apart, where the sheet has one; since 2026-11-13 that sum is over the amounts
above zero, and three of them are needed (*Two more registers*, below). Also
since 2026-11-13, no sum is stated that, with the store's others, gives one
permit's volume back (*No permit given back across splits*, below).

**The first register received: Lost Pines GCD's producer sheets (2026-11-02).**
The District answered its records request with one workbook a year for
2021-2025, each producer's permit total beside its monthly production, and
the sheet's own totals at the foot. `--producer-sheets FILE...` reads that
layout: each year enters as the sheet's printed totals (the permits' total,
acre-feet pumped, acre-feet exported) beside the same sums over every
producer row, with how many producer rows the printed pumped total adds and a
size distribution of the permit totals. No label is read, and no sum over
fewer than three producer rows is carried. → `district_permit_registers/
lost_pines_groundwater_conservation_district.json`.

| Year | Producer rows | Permitted, af/yr (printed) | Pumped, af (printed) | Its pumped total adds | Every producer row, af | Exported, af (printed) |
|---|---|---|---|---|---|---|
| 2021 | 23 | 118,274 | 20,622 | 17 of 23 | 27,845 | 5,470 |
| 2022 | 23 | 118,273 | 30,374 | 20 of 23 | 31,923 | 5,839 |
| 2023 | 23 | 136,773 | 32,357 | 20 of 23 | 33,478 | 5,338 |
| 2024 | 25 | 153,735 | 32,672 | 21 of 25 | 33,829 | 4,969 |
| 2025 | 25 | 156,790 | 34,445 | 21 of 25 | 35,828 | 5,092 |

- Each year's printed permit total is the sum of its producers' permit totals.
  Every producer row's months add to its year, and its year converts to its
  acre-feet, except one producer's row each year. That row carries acre-feet
  but no year in thousands of gallons, and the printed pumped total leaves it
  out every year.
- The sheets do not say why the printed pumped total leaves rows out, or
  whether exported water is counted inside it. Both figures are kept, side by
  side; neither is corrected.
- No row reads the store yet. The workbooks themselves stay in the git-ignored
  `records_requests/water/replies/frac24_23/`. Two other files came with them
  and are not imported: the District's registered wells list, dated
  2026-04-13 (5,106 wells; the public layer already read holds 5,239), and its
  water-level measurements (6,303 at 1,260 wells).

**Three registers through the importer (2026-11-11).** Menard County UWD's
list of 43 non-exempt wells, 7 with a permitted volume, was the first register
small enough to show that the importer would have given single permits back:
four of its sums were one well's own. Before any register went through it,
the importer was rewritten:

- A sum is carried only over three permits or more, for the register and for
  each use, county, aquifer, status and end year. Where the groups too small to
  state hold fewer than three permits between them, the smallest stated group's
  sum is withheld with theirs, and what is withheld is stated once, together.
- The median is the size bin the middle permit falls in. There is no largest
  permit's share, and no sum over permits picked by size.
- A use, an aquifer or a status is kept as the district spells it only when
  every word of it is a class word for its field; a county when it is one of
  the 254. Any other label is counted and not kept.
- The header may sit below a title. The unit is the one the volume column's
  header states. A column of amounts used is never the permitted volume. The
  sheet's own total is kept apart from the permits, with how many of them it
  adds.

| District | Received | Rows | With a volume | Permitted, af/yr | The sheet's own total |
|---|---|---|---|---|---|
| San Patricio County GCD | 2026-11-04 | 70 | 54 | 58,741 | 48,201: a sum over its first 44 rows, 38 of the 54 |
| Neches and Trinity Valleys GCD | 2026-11-04 | 610 | 604 | 73,466 | 73,466: all 604 |
| Menard County UWD | 2026-11-11 | 43 | 7 | 1,292 | none |

- San Patricio's sheet names no use, county or aquifer. 17 rows carry a metered
  use, 5 of them zero; the 12 above zero add to 2,855 as written, the column
  stating no unit, and their permits allow 10,346 acre-feet a year (as imported
  again on 2026-11-13). 6 rows are marked void.
- Neches and Trinity Valleys' sheet states each permit in gallons and in
  acre-feet, agreeing on all 604, and ends each permit five years after its
  issue: 323 end in 2030, with 47,146 acre-feet a year between them.
- Menard's four irrigation permits allow 940 acre-feet a year, and its four
  Hickory permits 940; the other three by use allow 352 together, as do the
  other three by aquifer.
- No row reads these stores yet. The sheets stay in the git-ignored
  `records_requests/water/replies/`. `oilfield-water.md` has the change in full
  (*The register importer under a floor of three*).

**Two more registers (2026-11-13).** Central Texas GCD's and Plum Creek CD's
answers of 11-10 were saved from Gmail with the attachment tool. Central Texas
GCD's list carries a reported amount on each of its 199 permits, 197 of them
zero, and the importer would have stated their sum, the other two permits'
own: a used column is now summed over its amounts above zero, and the floor
counts those rows alone (`district-permit-register-3`; the three registers
above were imported again under it).

| District | Received | Rows | With a volume | Permitted, af/yr | What is withheld |
|---|---|---|---|---|---|
| Central Texas GCD | 2026-11-10 | 199 permits | 132 | 8,482 | the reported sum; the pending and denied, together |
| Plum Creek CD | 2026-11-10 | 57 wells | 44 | 17,505 | the aquifer split; the poultry and commercial wells, together |

- Central Texas GCD's 118 approved permits allow 7,960 acre-feet a year; its
  Ellenburger-San Saba permits, 33, allow 5,765. The District sent its monthly
  production by well too, 2010 to date, which has no route yet.
- Plum Creek CD's list is of wells, and its header states no unit: it is read
  in acre-feet a year, the unit of the District's draft 2025 report, and each
  sum stated was checked against that report's permit table to hold three
  permits or more. Its 22 public supply wells hold 14,969 acre-feet a year.
  Its annual reports for 2011 to 2025 have no route yet.
- `oilfield-water.md` has both in full (*Two more registers, and a zero adds
  nothing*).

**No permit given back across splits, and Hemphill County UWCD's register
(2026-11-13).** Read through the importer as it stood, Hemphill County UWCD's
answer of 11-12 would have given one permit's volume back, though every sum it
stated was over three permits: its small production permits' sum, less those
written to end in 3003 to 3025, less the cancelled ones, was the one expired
small production permit's own. The importer's fourth version
(`district-permit-register-4`):

- treats every sum a store states as an equation over the permits' volumes,
  and after the floor of three withholds the smallest group sum that holds a
  permit given back, until none is. The held registers were audited the same
  way from their lists: none of the five already held gave a permit back;
- reads a permit's kind where `--map kind=<column>` names it, and never
  guesses it;
- ends a date more than a century after the list was received with no end in
  view, and reads a year up to 3999 from a date written as text;
- takes one county and one aquifer for a whole list without those columns,
  on the office's own word (`--county-for-all`, `--aquifer-for-all`).

| District | Received | Rows | With a volume | Permitted, af/yr | What is withheld |
|---|---|---|---|---|---|
| Hemphill County UWCD | 2026-11-12 | 273 permits | 139 | 7,385 | every kind's sum; four groups across splits |

- The office wrote that the District "all falls in Hemphill County and only
  Hemphill County and all our wells are in the Ogallala Aquifer". Its 124
  active permits allow 5,449 acre-feet a year; its 7 irrigation permits 1,742
  and its 4 livestock permits 195.
- Its "Type" column counts 134 drilling permits, with no amount, 125 small
  production permits, 13 large and one export permit. The 115 written to end
  in 3003 to 3025, a term of 999 years, are the active small production
  permits, which its Rule 5.119(b) says do not expire unless an order for a
  strategic conservation depletion area is issued: 2,138 acre-feet a year
  with no end in view.
- Central Texas GCD's six rows written to end in 3000, which read as unstated
  before, now have no end in view: 5 permits, 146 acre-feet a year.
- The District sent its metered production readings by well too, reported
  from December 2021 to October 2026, which have no route yet.
- `oilfield-water.md` has it in full (*Hemphill County UWCD's register, and no
  permit given back across splits*).

**Brewster County GCD's and Medina County GCD's registers, and what follows a
list's total (2026-11-14).** Brewster County GCD's workbook, its answer of
11-14, heads its holder column "Permitee", which the importer now drops by
name with one t as with two, and keeps a conversion from gallons below its own
total, which the fourth version read as a permit. In the fifth
(`district-permit-register-5`), a total whose formula adds the rows above it
closes the list: a row below it with no label is counted and not read. The six
registers held come out as they were but for the version.

| District | Received | Rows | With a volume | Permitted, af/yr | What is withheld |
|---|---|---|---|---|---|
| Brewster County GCD | 2026-11-14 | 19 | 14 | 1,754 | the industrial and irrigation permits, together; the Marathon's and the five with no aquifer named, together |
| Medina County GCD | 2026-11-13 | 151 permits | 151 | 66,064 | nothing |

- Brewster's 9 municipal permits allow 1,077 acre-feet a year and its 8 in the
  Igneous aquifer 658; the sheet's own total, a formula over the 14, gives the
  same 1,754. Its production by permit, 2006 to 2025, has no route yet.
- Medina's 133 irrigation permits allow 51,467 acre-feet a year. By aquifer,
  the Leona Gravel's 112 permits allow 36,335, the Trinity's 17 allow 15,206
  and the Carrizo-Wilcox's 22 allow 14,523. Its usage data, 2020 to 2024,
  comes summed by aquifer and year, and has no route yet.
- `oilfield-water.md` has both in full (*Brewster County GCD's and Medina
  County GCD's registers, and what follows a list's total*).

**Four more registers, and the importer's sixth version (2026-12-12).** Four
districts' lists, sent between 11-18 and 12-09 and read on 12-12, showed what
the fifth version could not read. The sixth (`district-permit-register-6`)
adds the class words their labels are made of, reads a list kept in two
sheets as one (`--sheet` more than once), reads a header that says "GPY" as
gallons a year, and never takes a column of what was produced for the
permitted volume. Where a stated group must be held back with a split's small
ones, the oil and gas class is now the last to go. The nine registers held
are not imported again and keep the version that read them: two were fetched
again and came out as they are held, and nothing in the other seven can move.

| District | Received | Rows | With a volume | Permitted, af/yr | What is withheld |
|---|---|---|---|---|---|
| Prairielands GCD | 2026-11-18 | 383 | 247 | 30,473 | the one livestock permit with the 9 of other uses |
| Southwestern Travis County GCD | 2026-11-18 | 34, in two sheets | 34 | 1,074 | two uses; three aquifers |
| Blanco-Pedernales GCD | 2026-11-23 | 78 | 69 | 2,636 | "Ellen/San Saba" (18) and two single permits |
| Lone Star GCD | 2026-12-09 | 1,345 | 1,324 | 141,603 | nothing |

- Prairielands' 8 permits that supply oil or gas production allow 497
  acre-feet a year, of 30,473; its 166 municipal permits allow 24,264.
- Three of the four sent production too, read by the production importer's
  second version into `data/water/district_reply_production/`: Prairielands'
  by well and month (20,154 acre-feet in 2025, by use and by county), Lone
  Star's by permit and year (86,046 in 2025) and Southwestern Travis County's a
  column a year (535 in 2025).
- Saratoga UWCD's four permits are not imported: their volumes are text in two
  units, one a range. Blanco-Pedernales' well database export has no route yet.
- `oilfield-water.md` has all of it in full (*Four more registers and three
  districts' production, and the importers that read them*).

**The groundwater line reads them (2026-11-14).** For a parcel in one of the
nine districts whose register is held, the groundwater line now says what the
District has already permitted, after what its own reports say was pumped: the
permits with a volume and what they allow, and the stated sums by aquifer and
by use, largest first, with what the store holds back said to be held back.
Lost Pines GCD's producer sheets give their latest year's printed totals. Only
sums the store states are said, so the line gives no permit back, and a label
the store did not keep is not named. Plum Creek CD's list is of permitted
wells and is said to be.

**What the offices report was used (2026-11-14).** Medina County GCD's answer
of 11-13 carried its usage report too, five pages for 2024 back to 2020: by
aquifer the water its permitted wells used, and its non-exempt total. A person
read every page into `data/water/district_reply_production.yaml`, and the
groundwater line now says it after the District's register: 7,242 acre-feet
pumped from non-exempt wells in 2024, and from 7,242 (2024) to 10,516 (2022)
acre-feet a year over the five. The report's Permitted and Acres Owned columns
are not kept: beside the register's own sums, a difference could be one
permit's volume. Central Texas GCD's production by well, Plum Creek CD's
annual reports and the other sheets of production still have no route, and
Brewster County GCD's sheets disagree on which permits produced, so none of
its figures is read yet.

**Hemphill County UWCD's readings (2026-11-14).** The District's answer of
11-12 carried its meter readings too: 333 of them from 2021-12-14 to
2026-10-13, each a well, the date it was reported and its acre-feet.
`import_district_production_readings.py` keeps them as yearly sums in
`data/water/district_reply_production/`, a year stated only where three wells
or more read above zero, and the groundwater line now says the latest full
year's, 3,518 acre-feet reported in 2025 from 17 wells, and the full years'
run, from 3,469 (2023) to 4,282 (2024). A reading counts in the year it was
reported, which is not always the year it was pumped: the District's December
2021 round alone adds 868 acre-feet, and 2026's readings through October
already pass every full year's. Only the well, date and acre-feet columns are
read; the notes and who reported each are passed over unread.

**Colorado County GCD's and San Patricio County GCD's sheets (2026-11-15).**
Two offices answered with summary sheets they typed themselves, a few cells
and not a row for each permit, and a person reads them cell by cell into
`district_reply_production.yaml`, as a printed report is read. Colorado County
GCD's of 11-02 gives the 2025 reported production by permit class, 28,012
acre-feet, beside the 295,129 acre-feet its permits total as of 2026-05-14,
and each class holds 66 permits or more by the sheet's own counts. San
Patricio County GCD's of 11-04 gives the acre-feet used each year from 2019 to
2025, 3,186 in 2025, and only its Total is kept: the District's register gives
no permit's use, so a use's own figure could be one permit's.

**Plum Creek CD's yearly reports (2026-11-15).** The District's answer of
11-10 carried its water-use reports for 2011 to 2024 and its draft for 2025,
each with a page for every permit holder. A person reads each report's own
district-total sentences alone into `district_reply_production.yaml`, and no
holder's figure: 1,903 acre-feet used in 2025 by the draft, against 17,467
acre-feet permitted, and from 1,504 (2020) to 2,375 (2011) acre-feet a year
over 2011 to 2025. The reports' splits by aquifer and by use are not kept,
since the District's register counts a single Carrizo permit and a single
industrial one. Beside that, the District estimates its exempt wells used 403
acre-feet in 2025, about 2.6 of it to drill oil and gas wells.

**Central Texas GCD's chart (2026-11-15).** The District's answer of 11-10
carried a chart it made of 2025's reported production by aquifer, sent twice
that day, the second marked UPDATED. A person read the UPDATED chart into
`district_reply_production.yaml` bar by bar, beside its text layer and the
office's own image of it, and the groundwater line now says six of its seven
bars as printed: 2,277.3 acre-feet from the Ellenburger, 420.5 from the
Trinity, 313.8 from the Alluvium, 208.5 from the Granite Gravel, 81.5 from the
Hickory and 11.2 from the Granite. The chart prints no total, and none is
made. Its Marble Falls bar is held back: the District's chart by permit, read
for its counts alone, shows two of that aquifer's three permits producing, so
the bar could be two permits' own. The monthly volumes by well still wait on
their unit.

**Jeff Davis County UWCD's billing sheets (2026-11-15).** The District's
answer of 11-04 carried its billing sheets for 2021 to 2025, a row for each
meter with its gallons and acre-feet and each owner's bill, and at the foot
the sheet's own SUM of its "Total AF" column. A person read that foot cell
alone from each, and a count of the owners' totals it adds, 19 to 22 a year:
the groundwater line now says 1,347 acre-feet billed in 2025, and from 1,347
(2025) to 1,653 (2022) acre-feet a year over 2021 to 2025, as billed. No row
is read: not the owners' names and addresses, the meters, the bills or the
gallons, which do not always agree with the acre-feet row by row.

**The oilfield lens says them too (2026-11-15).** For a parcel in a district
whose register or office's records are held, the oilfield lens's supply part
now says each of them, under the row "District permits and use (its own
records)": the groundwater line's own clause, word for word, dated by the day
the District's answer was received, beside TWDB's district map. A district's
published report is said the same way, dated by the day its store was read.
`oilfield-water.md` has the whole (*The district's own water records in the
oilfield lens*).

## What has to be asked, and how

58 authorities (REACHED_NO_PERMIT_RECORD 32, SITE_REFUSED 12, SITE_UNREACHABLE
7, NO_WEBSITE 7 — 57 before Lower Trinity was re-judged into the first set)
have shown no published record this crawl could see, and six more sit behind a
database application. For each of the 64,
`platform/bulk/prepare_district_requests.py` fills
`records_requests/water/district_permit_register_request_TEMPLATE.txt` into a
letter of its own under `records_requests/water/districts/`, asking under
Chapter 552 for two *existing* records — the permit register with use, county,
aquifer, volume, status and term; and reported production for the last five
years at whatever level the district already summarises it — with the charge
estimate first and a link accepted as a complete answer. Each letter carries
its readiness (2026-09-22: READY_TO_SEND 32, NEEDS_HUMAN_LOOK_FIRST 17,
NEEDS_CONTACT_ROUTE 7, NARROWED 8), the counties the TWDB boundary touches,
what the locator read and when, and — where a public service has since
supplied part of the record (HGSD's and FBSD's well registers, High Plains'
and South Plains' water levels) — what is already held and NOT asked for, the
ask narrowed to the remainder. A refused or unreachable site is a limitation
of this crawler, so those letters wait for a person to open the site once. The
contact route is the district's website, its TWDB entry and TCEQ's GCD contact
list; no officer's name or address is stored, **and nothing is sent by this
project on its own**: a letter goes only at Ethan's word, the first on
2026-10-31, and `data/water/district_request_queue.json` tracks sent, fee and
response per row from the send and reply logs.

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

## Production reports, read (2026-09-22)

The 158 candidate documents were opened (`fetch_production_reports.py`; text
layers cached, PDFs deleted): **58 carry production figure lines** across 9
districts, 12 are scans, 4 return 404 (Llano Estacado), 5 are not PDFs (two
of them Coastal Plains workbooks, read as such), 78 have text but no line
that reads like a production figure. A mark is a mark. What became
**datasets** (`build_district_production.py` → `district_production.json`,
one reader per layout, every figure with its document and page):

| district | counties | years | what the source prints | method |
|---|---|---|---|---|
| Clearwater UWCD | Bell | 2004–2025 | permitted / actual / % by formation (Edwards, Trinity and its three members, other); exempt-well estimate by aquifer (2019+) and as the all-wells summary's total (2004–2012); transport out; FY2004–2012 in the earlier labelled-line layout, FY2006 and FY2010 by OCR | reported by permittees, metered non-exempt wells; exempt use **estimated** |
| Coastal Plains GCD | Matagorda | 2005–2023 | permitted vs actual by year (each report restates the run), actual vs permitted by use class; MAG | reported by permittees (water use reports); 2018 by OCR of a rotated scan; 2022–23 from the district's workbooks |
| Panola County GCD | Panola | 2013–2024 (2019 is a scan) | one sentence a year, gallons with the printed acre-feet beside; permitted-out total in 2013 and 2016 | reported |
| Prairielands GCD | Ellis, Hill, Johnson, Somervell | 2021–2025 | reported non-exempt use in gallons; permitted from 2023 where the chart legend reconciles to the sentence | reported |
| Evergreen UWCD | Atascosa, Frio, Karnes, Wilson | 2024–2025 | 172,594 af reported for 2025 **by 72.3 % of permits** (partial, stated); 1,000,839 af permitted district-wide; exempt estimate 49,734; public supply as a use subset | reported (partial) / permitted / estimated |
| Panhandle GCD | 8 counties | 2019 | performance standard 1.1 A: 179,451 af metered — one report of ten prints the volume; nine print "Reported to the Board" | metered (flow meters) |
| Northern Trinity GCD | Tarrant, Parker, Hood, Montague | 2024 | the Annual Report's Groundwater Volume Report paragraph: two semi-annual reporting totals in gallons and the year's total with the District's own acre-feet conversion (a scan, read by OCR; the halves sum to the total; the seven "Water Production Report" documents are the reporting forms and print no total) | reported by permittees, metered non-exempt wells |

**Checked against the printed tables.** Clearwater's three formations sum to
its actual total in every year; where the source's own arithmetic slips
(FY2014's permitted total is 2,000 af off its rows) or its narrative is stale
(the FY2025 report repeats 2024's sentence under a 2025 table) the store
records that rather than correcting it. Coastal Plains' use rows sum to its
year total; the 2013 figure was restated by the District in 2014 and both are
held; the 2023 workbook's three use blocks that do not reconcile to the
sheet's own summary column are not stored per use. Panola's 2014 sentence
reads "by 2014" and is flagged. Nothing below the districts' own subtotals is
carried: Clearwater's Appendix D (wells by file number and name) and Coastal
Plains' per-permit rows were read only to the totals the sources print.

**On the line.** The groundwater line now says, after the district's rules
and fees: *the district's own FY 2025 Annual Report states 3,853 acre-feet
produced in 2025 (reported by permittees, calendar year, district-wide)
against 8,196 acre-feet permitted the same year — 47 % of the permitted
total, which is a fact about permits and reports, not unused water; reported
production 2013–2025 ran from 2,574 (2015) to 4,433 (2022) acre-feet, median
3,596 … A district total is not this parcel's share, not water available to a
buyer and not a sustainable yield; exempt wells sit outside the reported
figure.*

**Not read, and why.** Post Oak Savannah's annual reports are management-plan
compliance narratives with no production table (its compliance presentation
link is dead); Northern Trinity's "water production reports" are the forms;
Southeast Texas', Cow Creek's and the others' figure lines are fee rates,
per-capita text or available-production capacity, not pumping. The 12 scans
(Middle Pecos 5, Brazoria, Reeves, Panola 2019, Clearwater 2) are the next
OCR pass.

## The six database-only districts, probed (2026-09-22)

Public application configuration, ArcGIS item data and service endpoints
were read; nothing was logged into and no restriction was worked around.

| district | what the application is | what it serves | obstacle / next action |
|---|---|---|---|
| **High Plains UWCD No. 1** | its own ArcGIS server (`gis.hpwd.org`) behind `data.hpwd.org/map` | **observation wells with eleven annual readings each** (depth to water, saturated thickness, method, use; 2016–2026), a 90,901-well inventory with permit status and aquifer, aquifer boundaries, transducers | **acquired** → `district_water_levels.json`; the inventory is counted, never carried (no permit number, well id or location); no allocation volumes are served |
| **South Plains UWCD** | an ArcGIS instant app over a CSV item the District published | 139 wells, depth to water 2014–2025, coordinates | **acquired** → `district_water_levels.json`; the CSV states no unit, method or aquifer per well and none is inferred |
| Comal Trinity GCD | an ArcGIS Experience | layers 3 and 5 of TCEQ's Water Well Report Viewer (SDR wells) | locations only, and already held via the SDR database; no district permits or pumping; nothing to acquire here |
| Hickory UWCD No. 1 | ArcGIS instant apps | one feature layer per year of **rainfall** at the District's gauges | not permits, not levels; a rainfall layer is a candidate for the climate line, not this page |
| Blanco-Pedernales GCD | a HydrosCloud vendor portal (`/pub/maps/well`) | the map's data route (`/service/v1/getwellreportdata`) **redirects to a login**; the public page is a viewer with no export | blocked at a login — a person may use the viewer; the District is in the to-be-asked set |
| Middle Trinity GCD | a Halff CMV portal (`mtgcd.halff.com/Map/Public`) | its public services (`gisservices.halff.com`) carry aquifer bore cells, GAM availability and reference layers; the well/permit layers are not among them | no public well or permit service; the District is in the to-be-asked set |

**What the two networks add.** 1,448 wells and 16,013 measured readings, the
first district-published water-level series in the estate, rolled up per
county × aquifer over each well's own span (34 roll-ups; Bailey County's 79
Ogallala wells read a median +5.7 ft of depth to water 2016–2026, Armstrong's
ten −2.0 ft). On the USGS groundwater line a parcel within 10 km of one of
these wells is told the well, the distance, the first and last reading, the
change, the saturated thickness and the county median — measured at that
well, never the parcel's own water table.

## HGSD and FBSD: the crawler obstacle, and the route around it (2026-09-22)

Both subsidence districts' websites (`hgsubsidence.org`, `fbsubsidence.org`)
answer **HTTP 406 "Not Acceptable" from Mod_Security** to a fetcher that
identifies itself as one, while serving the same pages to a browser. That is a
**crawler obstacle, not an absent dataset**: the locator's SITE_REFUSED is a
statement about this crawler. No browser identity was borrowed to get past it.

The districts publish their data elsewhere, without login: the ArcGIS Online
organisation behind their map services holds 88 public items. Two of them are
the permit-well layers behind the districts' own "Well Radius Report" tools,
and those are read here.

| what | source | held | is not |
|---|---|---|---|
| **HGSD well register** | `HGWells_RR_gdb/FeatureServer/0` (public; data last edited 2026-04-24) | **15,206 wells** with intended use, status (decoded by the service's own domain — operable, plugged, capped, abandoned, void, not drilled, exempt…), year drilled, total depth, first screen, diameter, elevation | a permitted volume or a pumped volume — the layer has neither field |
| **FBSD well register** | `FBWells_RR_GDB/FeatureServer/0` (public; data last edited 2025-08-07) | **2,774 wells**, the same fields; its permit-term fields are printed blank on every row | an allocation |
| Regulatory-area withdrawals | `HGSD_Reg_Area_GW_Use_view` (already held, `subsidence.json`) | the district's reported MGD per area per calendar year, 150 area-years | these wells' share |

→ `data/water/subsidence_wells.json` (`build_subsidence_wells.py`): rows
checked against each service's own count; the District's well number, the
permittee, the physical address and the case number dropped at the row; 21
roll-ups (district × regulatory area and district × county, by use and by
status — counts, never volumes). On the subsidence line a parcel within a mile
of a registered well is told how many the register places within that mile,
what they are for, how many are filed operable, and the nearest one's
construction *as filed* — followed by the sentence that the register says
which wells and what for, never how much.

**Still not held, and why.** Permitted allocations per permit and per
regulatory area: the districts' permit database is not published as a dataset
(a third-party ArcGIS item of 595 City of Houston / Harris County wells,
"received from HGSD in 2019 July", carries per-well allocations and pumpage
1976–2019 — a republication by another agency, per-permittee, and not read).
The Annual Groundwater Report PDFs sit behind the same 406 for this crawler. Next
action: the records request in `records_requests/water/` asks each district
for permitted volume by regulatory area and calendar year, in a structured
export — nothing has been sent.

## Read after OCR, and a dashboard that answers the question (2026-09-22, later)

**The scans.** `ocr_production_reports.py` read the 12 SCAN_NEEDS_OCR
documents (one, Middle Pecos 2023, answered no bytes and is recorded as
such). Clearwater's FY2006 and FY2010 turned out to print the same labelled
lines the FY2004–2009 text layers print — "Volume Permitted for Non-Exempt
Wells in YYYY", "YYYY Annual Production (Non-Exempt Wells)", and a
"Production Summary for All Wells" table — so one more reader
(`_clearwater_early`) extends the Clearwater series back to **2004**:
permitted and produced by formation 2004–2010, produced-as-the-summary-prints
-it 2011–2012, the exempt estimate every year, every block checked against
its own printed total (an OCR'd year's method says "read by OCR from a
scan"). Brazoria's "2025 Annual Report" is the District's financial audit and
carries no production figure. Northern Trinity's 2024 Annual Report (a scan)
states the year's reported pumping as two semi-annual gallon totals and their
sum, 3,667,024,637 gallons ≈ 11,254 acre-feet, and is read as one more
district-year.

**Panhandle GCD's observation-well network.** The catalogue probe (below)
found the District's own Public Map feature service on ArcGIS Online, public
without login and edited 2026-08-12. Its "District Observation Well Network"
layer carries **765 wells with one depth-to-water column a year, 2015–2026**,
served as negative numbers (depth below land surface; stored positive, the
convention recorded) under TWDB state well numbers with the leading zero
dropped (the District's telemetry layer links the same numbers to
waterdatafortexas.org). `build_district_water_levels.py --only pgcd` adds it
as a fourth network — the store now holds **2,224 wells and 24,282 year
rows across four districts** — and counts the District's 15,387-well register
by county, status and primary use without carrying a row. Armstrong County's
25 Ogallala wells read a median +8.5 ft of depth to water 2015–2026.

**Panola 2019 and Reeves.** Panola's OCR'd 2019 Annual Report prints the
same sentence the text-layer years do, so the District's series is now
unbroken 2013–2024 (the 2019 method names the OCR). Reeves County GCD's
Annual Report prints the year's permit approvals ("10,507 AF allotted" to
historic-use applications, "8,584 AF" to operating permits) and no
production figure: those are volumes granted in a year, not a register total
and not pumping. They were first left out; they are now stored under their
own measure, `permits_approved_af`, as an ALLOCATION made in the year (see
"Reeves, stored as what it is" below). Middle Pecos's 2023 report answered no
bytes at its URL and stays SCAN_NEEDS_OCR.

**Middle Pecos GCD** (Pecos County — one of the heaviest-pumped counties in
the state). Its annual manager's reports are scans of a dashboard, and the
dashboard itself is public: `mpgcd.halff.com` serves, without login, the
routes its own charts read —

| route | what it returns | held as |
|---|---|---|
| `/Production/GetProduction` | 6,746 permittee production reports 2007–2025: year, month, gallons, acre-feet, aquifer, well use, county | district totals by year, and the District's own aquifer and use subtotals (`district_production.json`, scope `aquifer` / `use`); per-report rows are quasi-identifiers and are NOT kept |
| `/Production/GetManagementZoneProduction` | the same by management zone | zone subtotals with the note that they do not sum to the district total (reports without a zone are absent from that route) |
| `/api/HydroVuWaterLevelAPI/Get` | 17,534 near-daily depth-to-water readings 2021→ from 11 telemetered monitor wells | `district_water_levels.json`, one row per well-year (median, count, first and last date), joined to the District's public well layer for the TWDB state well number and coordinates; the dashboard's well names (owners) dropped |
| `MPGCD_Wells_PROD/MapServer/0` | the District's 3,893-well register (state well number, depth, use, status, aquifer id, owner id …) | not yet imported — a register with per-well fields, to be taken under the subsidence-wells retention rule in a later batch |

Gallons and acre-feet agree on every row (325,851 gal/af); aquifer and use
subtotals sum to the year exactly. The 2021 report's printed annual totals
(OCR) agree with the dashboard's sums today for 2007–2008 and 2010–2018, and
differ for 2009 (99,625 printed, 111,836 today), 2019 and 2020 — late
reports revise a year, and the printed figure is kept beside today's as the
2022 statement (the report's PDF date). The groundwater line for a Pecos
County parcel now states the district's reported production year by year
(2011's 136,393 acre-feet the high, 2007's 72,880 the low), and the USGS
groundwater line adds the nearest telemetered monitor well's yearly medians,
said to be medians and not readings on a named day.

## The ArcGIS Online catalogue, searched for every authority (2026-09-22)

The route on which four networks and two registers were found — a public
feature service behind a map the district's site embeds — had never been
searched as such. `probe_district_agol.py` asks the public catalogue for
items naming each of the 101 authorities (its distinctive words, or its
whole short name where it has none), keeps the public feature services and
CSV items whose own extent touches Texas, reads every layer's fields, and
classifies each layer BY ITS FIELD NAMES — WATER_LEVELS, PRODUCTION,
PERMITS, WELLS_ONLY, OTHER — with whose account the item sits in beside it,
so a third party's republication or a consultant's unrelated project is
visible as such. A class is a reading of names: it says a layer may carry the
record. → `data/water/district_agol_probe.json`.

**No user names (2026-11-13).** The store kept each item's ArcGIS user name
until 2026-11-13. Several were individuals' e-mail addresses (a student's at
a college, two consultants', a town employee's), and others look built from
people's names. A user name is no longer kept. Each item now says whether the
name carried the district's own words (`owner_names_the_district`), the
organisation of a user name that was an e-mail address (`owner_organisation`,
its domain) and, in words, whose account it is (`owner_kind`): one whose name
carries the district's, an account at a named organisation, or another. The
held store was rewritten in place by the probe's own `owner_fields()`, with no
new search, so its items, layers, classes and probe date are those of
2026-09-22. The ETL suite holds that no item keeps a user name and that no
e-mail address is left anywhere in the store.

| result | count |
|---|---:|
| authorities searched | 101 |
| authorities with a kept item | 15 |
| layers classified | 309, in 15 districts |
| districts with a layer read as water levels | 3 (Panhandle — real, acquired; Edwards Aquifer Authority — a stream gain-loss study's observation table, 0 rows; Mesa UWCD — a consultant's Colorado project whose extent passes the box test, kept with its account's organisation as the noise it is) |
| districts with a layer read as production or permits | Edwards Aquifer Authority (a one-feature "WeelsDB" with entity names, not read), Kinney County GCD (111 static wells and rain gauges with a "Permitted" flag and owner names — imported as a monitoring inventory, owners dropped; below), Prairielands GCD (105 well points from a consultant, a register with names — imported as a consultant's subset, names dropped; below) |

**What it yielded.** Panhandle GCD's observation-well network (above) — the
one district-published water-level series the website crawl had no way to
see, because the site embeds a map and names no file. Everything else the
catalogue holds under a district's name is boundaries, precincts, aquifer
surfaces, or the subsidence districts' own layers already read. The probe
re-runs cheaply (layers already described are reused by item id and
re-judged) and belongs in the acquisition loop whenever a district is asked
or answers.

## The three leads, imported; a sampling network the same map carried (2026-09-22, later)

Every lead the probe left is now a dataset or a recorded refusal, and each is
named for what it is rather than for what a field name suggests
(`build_district_well_registers.py` → `data/water/district_well_registers.json.gz`;
`build_district_water_quality.py` → `data/water/district_water_quality.json`).

**Middle Pecos GCD's register — 3,893 wells, the District's own.** The
dashboard's Map/Public page loads a map service on the District's vendor's
server (gisservices.halff.com, `MPGCD_Wells_PROD`, "All Wells"). Its
"All Wells" layer carries every field as a code (WellUseId, WellStatusId,
AquiferId, CountyId, PumpTypeId, Exempt 1/2/3) and no domain; the same
service's companion layers carry the words — "Wells by Exempt Status" the use
and exempt words for every row, "Monitor Wells" the status, aquifer, county
and pump-type words for its 141 rows. The builder learns each code's word
from the monitor wells beside the all-wells codes for the same Id, refuses if
a code names two words, and leaves a code no monitor well carries as
"code N (undecoded by any public layer)" — 10 wells on aquifer code 32, 6 on
27, 12 on status code 3, and four pump-type codes stay codes. The county code
is the alphabetical index of the Texas county (186 Pecos, 195 Reeves, 53
Crockett), checked against the county list here and against the monitor
wells' own county words. 547 rows the District flags `Confidential = 1` are
counted and not carried. Kept per row: state well number where the layer's
value is seven digits (388; 'Not Equipped', '53-01-914' and two short
strings noted, not keyed), grid cell, position, elevation, aquifer, county,
use, exempt, monitoring flag, status, well type, depth, casing, pump depth,
pump size, pump type, maximum and pump capacity, static level as filed,
casing height, SDR and plugging report numbers, and the application,
drilling, completion and plugging years. Dropped: the District's well id and
legacy id, well name, address, parcel id, property area, distance to the
property line, owner, land-owner, operator, driller, installer and plugger
ids, comment and construction notes. The service states no unit; the store
says the field names imply feet, inches and gallons per minute and that
PumpSize's unit is not implied. ProductionRate and ProductionRateEquipped
are blank on every row: the register carries no pumping and no permitted
volume, and none is inferred.

| Middle Pecos register | count |
|---|---:|
| rows served / read | 3,893 / 3,893 |
| carried / confidential, counted | 3,346 / 547 |
| by county | Pecos 3,328 · Reeves 14 · Crockett 3 · unstated 1 |
| by aquifer | Edwards-Trinity 2,346 · Edwards-Trinity & Pecos Valley 503 · Pecos Valley 402 · Rustler 47 · Capitan Reef Complex 14 · two undecoded codes 16 · unstated 17 |
| by use | Domestic and Livestock 2,203 · Irrigation 430 · Industrial 228 · Public Supply 35 · Monitored 21 · Aquaculture 16 · Domestic 11 · unstated 389 (and Rig Supply, Stock, Fracking Supply… on the confidential rows) |
| exempt / non-exempt / unknown | 2,368 / 975 / 3 |
| with a depth / a static level / a state well number | 1,479 / 663 / 388 |

**Prairielands GCD — 105 points, a consultant's subset.** The ArcGIS Online
item is owned by the account CAI_Austin, not the District; it carries the
District's register fields (PGCD-000nnn ids, use, status, exempt, aquifer,
depth, static level, the test as printed: "Pump - Yield: 40 gpm") for 105
wells in Johnson (88) and Ellis (17) counties, served in State Plane Texas
North Central (EPSG 2276) and re-projected on request. Every row's Distance
field is 0, 50 or 55, which reads as a buffer export around chosen points;
the item does not say. The store carries the 105 as
`registered well (consultant-published subset)`, drops owner, land-owner,
operator, driller, plugger, address, parcel id, the District's id and the
well name, keeps the 8 seven-digit state well numbers (7 rows print
'00000'), and the line says on every use that this is not the District's
register and not a count of its wells. A lead, kept as a lead's worth.

**Kinney County GCD — 111 points, a DRAFT monitoring inventory.** The view
`Kinney_County_Groundwater_Conservation_District_Monitoring_Wells_view` is
titled DRAFT and owned by the account u06364ARC (the rows carry an EcoKai id,
a consultant's). It places the monitoring network: 40 Automated, 26 Direct
Read, 14 Instrumented Only, 4 Historical, 4 Reported by Others static-level
points and 23 Rain Gauges, with the aquifer as the consultant labels it
(Austin-Chalk 24, Trinity Plateau subcrop/outcrop 32, Edwards BFZ 16, blank
30), a Permitted flag (11 of 111), casing and depth, and TWDB well numbers
on 35 (two with a trailing "?", noted, not keyed). Owner/Manager, the site
names (Monitoring_ID, often an owner's surname) and the local well name are
dropped. The layer carries no reading — no water level, no rainfall total —
and the store and the line say so. A rain gauge is stored as a rain gauge,
never counted as a well.

**Panhandle GCD's water-quality network — 305 wells, three rounds.** The
same public feature service behind the District's Public Map carries a
"District Water Quality Monitoring Network" layer the probe classed
WELLS_ONLY: 305 wells with nitrate, fluoride, chloride, iron, sulfate and TDS
for the 2021–2022 (145 wells sampled), 2023–2024 (255) and 2025–2026 (270 so
far; 35 marked "Undetermined - Not Sampled 2025/2026") rounds, the District's
own groundwater-quality index word for the current round (Excellent 192,
Good 36, Poor 29, Very Poor 4, Unsuitable 9), a monitoring code (WQ1 170,
WQ2 135) and the last field visit (2025: 170, 2026: 135). Well numbers are
TWDB state well numbers with the leading zero dropped (268 of 305), restored
here. The layer states no unit; the store records mg/L as IMPLIED — the unit
TWDB's GWDB and the District's reports use for these six constituents, and
the range the values sit in — and says so on the line. A printed 0 (iron on
most rows) may be a non-detect and is kept as printed with that note; a
blank cell is no sample in that round and is absent, never a zero. Roll-ups
per county and aquifer give the 2025–2026 median TDS and nitrate and the
counts above 1,000 and 10 mg/L; no standard is applied to any well. Armstrong
County: 33 wells, 29 sampled in 2025–2026, median TDS 342 mg/L, 5 above
1,000.

**What each adds to a parcel.** The USGS groundwater line, after the USGS
site and the district's own level network, now carries: the district's
register within a mile (how many wells, what for, how many filed active or
out of use, the nearest as filed with its depth, static level, casing,
exempt status and state well number, and the county's whole register with
its median filed depth) — or the consultant's subset, or the DRAFT network,
each named as such; and Panhandle GCD's own sample within 10 km (the well by
state well number, its last round's six values with the unit caveat, the
District's word for it, the county median and the count above 1,000). A
Fort Stockton parcel is told the District's register places 35 wells within
a mile, 23 of them domestic and livestock, 18 filed active, the nearest an
irrigation well 360 ft deep on the Edwards-Trinity; and that a register says
which wells and what for, never how much.

**Reeves, stored as what it is.** The 2025 Annual Report's Goal 1 summary
"2024 Information from RCGCD database" — 9 historic-use applications
approved, 10,507 AF allotted; 53 drilling permits approved; 12 operating
production permits approved, 8,584 AF allotted; and "64 wells were
registered in 2025: 4 Exempt, 60 Non-exempt" — is read by `read_reeves` into
a fourth measure kept apart from the other three: `permits_approved_af`, the
acre-feet allotted under approvals made in the year (two category rows and a
TOTAL of 19,091 that is the sum of the printed parts), with the permit
counts, the drilling permits and the well registrations beside it and an
`is_not` on the row. The groundwater line for a Reeves County parcel says the
District approved 21 permits allotting 19,091 acre-feet in 2024, and that a
volume allotted under a year's approvals is an allocation made that year —
not the register's permitted total, not what was pumped, and not water
available to a buyer. Nothing is inferred from it.

**Middle Pecos's 2023 Annual Manager's Report, OCR'd.** The PDF that
answered zero bytes on the first pass now answers 3.7 MB; 57 pages OCR'd to
64,717 characters. Its production figures are a screenshot of the
dashboard's chart, and the chart's numbers OCR illegibly ("9962864
13092411 136,593 57 122.620"); no figure is taken from it. The dashboard
route already supplies 2023 (94,756 acre-feet by the District's own service, as the store holds it) and
remains the source. The document is marked as read in its `.meta.json` and
stays SCAN_NEEDS_OCR in the verification store, which records the first
fetch.

## The vendor host behind the dashboards: twenty-three registers on one server (2026-09-22, later)

The route that gave Middle Pecos's register — the map service its dashboard
loads on its vendor's server — was one folder of many. gisservices.halff.com
lists a folder per district with a `<District>_Wells` map service for about
thirty groundwater districts (Halff's GMS product), each carrying a "Wells
for Search" layer whose words (use, status, aquifer, county, exempt) sit
beside the register's construction fields and the owner, address and parcel
identity a row is filed under. Eleven of those districts' own websites link
a `<district>.halff.com` dashboard; twenty-one dashboards answer at
`/Map/Public` without login and name the services they load.

**The rule.** A service is read ONLY where the district's own public map
page loads it, or where the district labelled the service or layer Public
(`_Public`, `PROD_PUBLIC`, "Wells for Search public", "All Wells Data
Public"); the evidence is recorded on every source. Five services on the
same host meet neither test and are listed in the store as not read —
Brazos Valley (7,823 rows), Gonzales (5,964; its "Wells with Water Levels"
and "Wells with Water Quality" layers carry positions only), Hemphill
(2,228), Presidio (916) and the GMA 4 compilation (3,040). A "- Secure"
twin of a public layer is never read; a layer's own Confidential flag is
honoured (68 rows across the host counted and not carried, beside Middle
Pecos's 547). The identity fields are dropped at the row as everywhere
else; a row with no county filed is placed in one by its position and
flagged as such (Panola's and Rusk's public layers file none; Evergreen's
and Brazoria's most).

**Two reader shapes.** The words layer is read as it is. Pecan Valley's
"All Wells" carries codes and no domain, so its words are learned from the
service's own "Wells by …" and "For Search" layers by Id — the Middle Pecos
method generalised, refused if a code names two words, the county code
checked against the alphabetical index — and its pump-type codes, which no
companion layer names, stay codes.

| register (build_district_well_registers.py → district_well_registers.json.gz) | carried | served | evidence |
|---|---:|---:|---|
| Middle Trinity GCD | 31,226 | 31,233 | mtgcd.halff.com/Map/Public (linked from the District's site) — the "no public well service" finding of batch 7 closes |
| North Plains GCD | 20,011 | 20,011 | npgcd.halff.com/Map/Public (the "Winter Water Level Well?" layer: the register with the District's winter-measurement flag) |
| Panhandle GCD | 15,430 | 15,437 | panhandlegcd.halff.com/Map/Public |
| Fayette County GCD | 13,089 | 13,095 | fcgcd.halff.com/Map/Public |
| Post Oak Savannah GCD | 11,339 | 11,339 | "All Wells Data Public", posgcd.halff.com |
| Brazoria County GCD | 10,315 | 10,315 | bcgroundwater.halff.com/Map/Public |
| Cow Creek GCD | 9,575 | 9,575 | cowcreekgcd.halff.com/Map/Public |
| Evergreen UWCD | 8,493 | 8,493 | euwcd.halff.com/Map/Public |
| Rusk County GCD | 5,699 | 5,699 | rcgcd.halff.com/Map/Public (its "Well Owners" service is not read) |
| Sandy Land UWCD | 5,575 | 5,575 | sandylanduwcd.halff.com/Map/Public |
| Mid-East Texas GCD | 5,467 | 5,467 | metgcd.halff.com/Map/Public |
| Lost Pines GCD | 5,239 | 5,252 | lostpinesgcd.halff.com/Map/Public |
| Panola County GCD | 5,008 | 5,008 | PCGCD_Wells_Prod_Public, pcgcd.halff.com |
| Northern Trinity GCD | 4,568 | 4,573 | ntgcd.halff.com/Map/Public |
| Pecan Valley GCD | 4,560 | 4,577 | pvgcd.halff.com/Map/Public (coded; DeWitt, Karnes, Gonzales) |
| Brush Country GCD | 3,701 | 3,701 | BrushCountryGCD_Wells_Prod_Public |
| Prairielands GCD | 3,482 | 3,488 | prairielandsgcd.halff.com/Map/Public — the District's own register, beside which the consultant's 105-point subset stays a subset |
| Reeves County GCD | 3,460 | 3,460 | Reeves_Wells_PROD_Public |
| Middle Pecos GCD | 3,346 | 3,893 | mpgcd.halff.com/Map/Public (547 Confidential rows counted) |
| Trinity Glen Rose GCD | 2,303 | 2,303 | TGRGCD_PROD_PUBLIC, trinityglenrosegcd.halff.com |
| Starr County DGCD | 1,649 | 1,649 | StarrCountyGCD_Wells_Prod_Public (the District lists no website) |
| Brewster County GCD | 1,182 | 1,182 | the service's own "Wells for Search public" layer |
| Duval County GCD | 965 | 965 | duvalgcd.halff.com/Map/Public |
| Culberson County GCD | 945 | 945 | Wells_PROD_Public |

The store: 176,820 wells across 25 districts and 110 counties (29,137 with
a state well number, 117,241 with a depth, 29,850 with a static level as
filed), 399 county × aquifer roll-ups as counts and medians. No layer
carries a permitted or pumped volume, and none is inferred.

**A water-level table, on the same host.** Mid-East Texas GCD's service
carries `METGCD.DBO.WaterLevel`: 6,355 dated depth-to-water readings on
4,509 wells, each noting who measured and how ("Measurement by driller,
method unspecified", "TWDB measurement by steel tape", "Measurement by
District via E-line"). Most wells carry one reading filed at drilling — a
register's static levels with dates, not a monitoring network — and the
levels store says so: 4,441 wells (53 placeholder 1901 dates and 15 zero
depths dropped and counted), 113 with two or more years, one row per
well-year with the count, dates and method words. The district-levels clause
tells a dated field reading apart from telemetry and a winter reading. The
levels store: 5 districts, 6,665 wells, 30,345 year rows.

**What the letters now ask.** Every district whose register is held stops
being asked for it: `prepare_district_requests.py` narrows those letters to
the permitted annual volumes and reported production the public layer does
not carry, and Middle Trinity's letter no longer asks for "an export of the
well and permit layers behind the District's map".

**What a parcel is told.** The register within a mile, for every district
read — how many wells, what for, how many filed active or out of use, the
nearest as filed, the county's whole register with its median filed depth
— and for Mid-East Texas the nearest well the District or TWDB measured on a
date, with the method. A Stephenville parcel in Middle Trinity's district,
which batch 7 could only tell "the well and permit layers are not public",
is now told the District's register places its neighbours' wells, what
they are for and how deep they were filed.

## The allocation unit and the drilling permit, from the same public service (2026-09-22, later)

North Plains GCD's public map page loads a service that carries two layers
beside its well register, and both are what a district's permit machinery
looks like from the outside. `build_district_production_units.py` reads them
into `data/water/district_production_units.json` and
`data/water/district_drilling_permits.json`; `districtunits.py` renders them.

| layer | rows | what it is | what is carried | what is dropped |
|---|---|---|---|---|
| GPU | 5,707 served, 5,675 with a shape, 3,069,519 acres | the District's Groundwater Production Units — the tracts its per-acre allowance attaches to (Rule 8.3: 1.5 acre-feet per acre per year per unit, a unit being up to 1,600 acres; `district_rules.yaml`, VERIFIED) | the polygon, its acreage and type (Non-Reporting 2,149; Single Unit 1,813; Joined 1,133; Dormant 528; City Unit Property 38; Rig Supply 13), a CBE flag kept as printed because the service does not say what it stands for (233 Yes), county by centroid | unit number, name, and the note field, which carries a person's telephone number and e-mail |
| Permits by Status | 20,006 | the drilling-permit register (vw_PermitListing), 1950 to date: Complete 19,264; Cancelled 501; Administrative 153; Post-Drill Inspection 82; Permit 4; Pre-Drill Inspection 2 | status, application, approval and expiration years (the service's 1900-01-01 placeholder read as no date: 10,175 approvals, 1,108 applications, 63 expirations), the position EXPECTED at application, county by that position | permit number, applicant, driller, unit number |

The counts above are the first read, 2026-09-22. Both layers were read again on 2026-11-02, when the permits' positions
began keeping every decimal the service gives (oilfield-water round 9, step 80): 5,685 units served, 5,653 with a shape,
3,073,268 acres; 20,044 permits — Complete 19,287; Cancelled 501; Administrative 150; Post-Drill Inspection 75; Board 25,
a status the register did not carry in September; Permit 5; Pre-Drill Inspection 1.

What a parcel is now told, on the district line: the unit its centroid
falls in, the unit's acreage and type, and the unit's allowable annual
production under the rule as adopted — "a 425-acre unit the District types
'Non-Reporting', which at the District's own 1.5 acre-feet per acre per
year is an allowable annual production of 637 acre-feet for the unit as a
whole, before any management-zone reduction (Rule 8.4) — the existing
unit's ceiling under the rule, not a permit, not a metered or reported
volume, and never water available to a new project"; where the layer places
no unit at the centroid, that it places none, which is not a finding about
the groundwater. On the USGS groundwater line: how many drilling permits
the register places within a mile, their years and statuses, the nearest
one, and the county's register — "a drilling permit says a well was applied
for at an expected position, never how much it may pump — the register
carries no volume".

Middle Trinity's register rows now carry the District's own permit type
(Grandfather 5,096, Operating 2,240, the rest unset), joined by the service's
Id from the "Wells by Permit Type" layer of the same public service before
the Id is dropped, and the register clause says "grandfather permit" or
"operating permit" beside the nearest well's construction.

None of the other twenty-two Halff-hosted public services carries a unit or
permit layer; the ones that do (Gonzales's "Permitted Wells", UBCWCID's
permits) sit on services with no public page and are not read.

## High Plains UWCD, read from its own server in full (2026-09-22, later)

Batch 7 read High Plains UWCD's observation wells from its own ArcGIS
server (gis.hpwd.org) and kept only COUNTS from its well inventory. The
District's public map (map.hpwd.org, linked from hpwd.org) draws more from
that server, and this batch reads it:

| what | rows | store | what is carried | what is dropped |
|---|---|---|---|---|
| the register, as the map draws it ("Permitted/Registered" 80,109; "All Others" 22,568) | 102,677 | `district_well_registers.json.gz`, source `high_plains` | permit type (Permitted 79,844; Registered 183; Cancelled 3; the rest unset), status (Current 79,843; Voided 6,553; Cancelled 4,245), use (Irrigation 72,765), aquifer, county, total depth, the base of the aquifer at the well (depth and elevation), the layer a row came from, whether a document is on file, the District's specific-capacity and well-log flags as filed | WellID, DistrictNumber, PermitNumber |
| the water-level history behind the map (WebMapWaterLevels: 1,366 wells, 17,469 measurements, 1976 to date) | 15,453 readings joined | `district_water_levels.json`, source `hpwd_water_level_history` | one depth to water a year per well, merged into the observation rows by state well number (1,736 years added to wells the observation layer carries; 67 history-only wells with 170 readings; 1,732 same-year duplicate rows in the table counted, the first kept), the method and status left as the codes the service prints | WellID once joined; measurements for wells the public layer does not draw, counted |
| the 2026 aquifer atlas and the Dockum study | 1,215 lines; 274 tests; 260 samples | `district_aquifer_atlas.json` | see the coverage document | the contour template's name, telephone and technician |

The register clause now says, for a Lubbock parcel, which of the
District's wells lie within a mile, that they are permitted and current,
and Lubbock County's whole register; the levels clause reaches back to
1987 for the county's median change where the history table carries it.
None of it is a volume: the register carries no permitted or pumped
quantity, and the batch-7 inventory count (90,901) differs from the map's
two layers (102,677) because they are different views of the District's
database, a difference recorded rather than reconciled.

## Two more districts' own accounts: Hickory UWCD's PUBLIC layer and Barton Springs' monitor sites (2026-09-22, later)

The locator's saved crawl records which districts link ArcGIS Online items
from their own websites; reading those items' public data lists the layers
they draw, and two districts' own accounts carry what the Halff host does
not:

| district | what | rows | store | carried | dropped |
|---|---|---|---|---|---|
| Hickory UWCD No. 1 (Mason, McCulloch, San Saba, Menard, Kimble, Concho) | the well register as the District's own 'Public' web map draws it — a layer the District named 'july2026wellsPUBLIC' (its website's all-in-one map draws the January 2026 layer of the same register) | 6,135 | `district_well_registers.json.gz`, source `hickory` | use (D&S 4,189, the District's code for domestic and stock; plugged 801; irrigation 510), formation, depth, static level as filed, casing size, type and depth, pump setting, power, lift, yield as filed, the aquifer's top, base and net thickness at the well, and the TWDB well-report number | the District's field id, the well name, the driller, the log link (which repeats the report number) |
| Hickory UWCD No. 1 | its two water-level layers, 'Water Levels 2026' (2025 and 2026) and 'StaticWaterLevels' (2016–2023, spring and fall 2024), joined by TWDB's seven-digit well number | 110 wells on each layer; 96 with a reading, 728 readings 2016–2026; 18 printed zeros read as missing | `district_water_levels.json`, source `hickory_water_levels` | one depth to water a year (2024 keeps the fall reading with the spring beside it); the method is not stated | the per-well PDF links, the layers' own change fields |
| Barton Springs/Edwards Aquifer CD (Hays, Travis) | its groundwater-monitoring network — the 2019 monitor-site layer the 'Monitoring Sites' web map embedded on bseacd.org draws | 82 sites (48 periodic, 34 continuous) | `district_well_registers.json.gz`, source `bseacd`, kind 'monitoring point' | state well number, monitoring type, county, aquifer code and setting, depth, filed period of record, borehole and casing, the filed range of depth to water, yield, specific capacity, drawdown and conductivity as filed | the well name, owner, contact, telephone, e-mail, address, directions, comments, and the probe, cable and access fields |

The register clause now names how each district publishes — "the
PUBLIC-named well layer of its own web map, on its own ArcGIS Online
account" for Hickory, "the District's own monitor-site layer, drawn by the
map its website embeds" for Barton Springs — expands Hickory's D&S code,
and no longer says "filed no status filed" where a register files none.
Hickory's letter in the request queue stops asking for the register and
the water levels it now holds. What none of it is: a count, a use, a
static level as filed or a monitoring point is not a volume, a yield or a
supply.


## The Edwards Aquifer Authority's own monitoring wells, day by day since 1932 (2026-09-22, later)

The Authority's website links its data portal (data.edwardsaquifer.org),
whose Groundwater page lists every monitoring well the Authority reads and
whose per-site page embeds the site's whole daily high water elevation
record with a status on every day and a table of the site's sensors.
`build_eaa_wells.py` reads the 68 sites into `data/water/eaa_wells.json`;
`eaawells.py` renders the nearest one within 10 miles on the USGS
groundwater line.

| what | rows | carried | dropped |
|---|---|---|---|
| the Authority's monitoring wells (61 active, 7 historic; Bexar 30, Comal 17, Uvalde 9, Medina 7, Hays 4, Atascosa 1) | 68 sites, 64 with a daily-high record, 252,649 days 1932-11-12 (J-17) to the day before the read; 4 sites the portal lists no sensor for | site code, county, basin, aquifer zone, aquifer, position, land elevation, well depth, status, TWDB state well number, USGS site number, the sensor table (the 15-minute DTW/WLE sensors counted — 1,195,691 readings at J-17 — not carried), year rows (days, lowest/median/highest daily high and the matching depths, status mix), the record's dated highest and lowest days, the latest day and its status | the site NAME for every site but the two index wells (the portal names some sites after the private owner of the well), the comment field (measuring-point and yard notes), the entity field, the Authority's GIS id, the TWDB report link |
| the index wells' stage levels | J-17 (San Antonio Pool: below 660/650/640/630/625 ft msl for Stages I–V, cuts 20–44%), J-27 (Uvalde Pool: below 850/845/842/840 ft for II–V) | carried beside the two sites from `eaa_program.json`, with the rule's own words that a stage follows 10-day averages at the index well and the springs, never one day's reading | — |

Counts: each site's days are counted against the portal's own sensor table;
one site's page carries three fewer days than the table counts (recorded on
the row); a site is refused where the page carries more than the table or
falls short by over one percent. What a parcel is told: "the Edwards
Aquifer Authority's own monitoring well J17WL (J-17 San Antonio Pool Index)
— state well 6837203, Bexar County, artesian zone, 874 ft deep — 0.4 mi
away, has a daily high water elevation on 33,483 days 1932-11-12 to
2026-09-20: latest 640.1 ft above sea level (90.7 ft below land surface) on
2026-09-20, provisional; the record's lowest 612.5 ft (1956-08-17) and
highest 703.3 ft (1992-06-14); the yearly median of daily highs 2015 → 2025:
648.5 → 629.4 ft, lower by 19.2 ft; as the San Antonio Pool's index well
(J-17) the Authority declares critical-period stages when its 10-day
average falls below 660 (I, 20%), … and 625 ft (V, 44%); the latest daily
high sits below the Stage II level — a stage follows 10-day averages and
springflow, never one day's reading". What none of it is: a daily high is
the Authority's reading at its well, provisional unless approved (the
portal's own words: all data are provisional unless otherwise stated) —
not the water table under any parcel, not a yield, not a permit and not a
supply; the Authority's permitted pool is closed and a level at its well
says nothing about what a tract may obtain. The portal's 18 spring and
stream sites and 85 rain gauges are listed and not yet read.


## Barton Springs/EACD's own file of active permitted wells (2026-09-22, later)

The District's well-data application (welldata.bseacd.org, linked from
bseacd.org) names a zipped shapefile of the District's ACTIVE PERMITTED
WELLS as its public download, refreshed daily. `build_district_well_registers.py
--only bseacd_permits` reads it (a new `shapefile_register` reader, the file
counted against its own feature count) into the register store as kind
'permitted well (active)', beside the District's 82-site monitoring
network; the register clause renders it within a mile.

| what | rows | carried | dropped |
|---|---|---|---|
| every well holding a current District permit (Hays 247, Travis 106) | 353 (Individual Production Permit 209, Limited Production Permit 142, one retired non-exempt, one exempt; 351 non-exempt) | county, town, watershed, TWDB grid cell, position, elevation, management zone (Eastern Edwards 209, Edwards Outcrop 66, Western Edwards 65, Trinity Outcrop 6), the district whose permit the well holds (BSEACD 273; the Edwards Aquifer Authority 74; Plum Creek CD 6), exempt/non-exempt, permit class, primary and secondary use (domestic 142, public water supply 109, commercial 53, irrigation 37, industrial 11), drilled year, depth, bore diameter, aquifer group, aquifer unit, formation | the District's well id, the street address, the permit-holder-and-number field, the driller |

The roll-ups now carry the publication they belong to (`kind`: register or
monitoring), so a district's monitoring network is rolled up apart from its
register and the clause's county roll-up is the register's. What a parcel is
told: "Barton Springs/EACD's own file of ACTIVE PERMITTED wells (the daily
export its well-data application publishes, read 2026-09-22) places 12 wells
holding a current permit within 1 mi (12 Individual Production Permits) — 9
public water supply, 2 commercial, 1 irrigation; no status field on the file —
nearest 0.21 mi away (public water supply, Edwards, 390 ft deep, non-exempt,
an Individual Production Permit, drilled 1954); the file holds 247 permitted
wells across the whole of Hays County … A register says which wells and what
for, never how much … a permit's class says under which of the District's
rules the well was permitted, never its volume". The application's backend
(a vendor host the app names) answers its data routes only with
authorisation, and the one route that answered without it returned
registrants' personal details — it was not read further and nothing from it
was retained; the permitted volumes stay on the request queue's ask.


## Headwaters GCD: twenty-three years of permits, permitted and pumped, and its monitor wells since 1966 (2026-09-22, later)

Headwaters GCD (Kerr County) links seven PDFs from its own Water Data page
(hgcd.org/water-data). Two carry production and four carry water levels
(the Lower Trinity history sheet was found and read in the correction
below, on 2026-09-22, later still);
the sixth (a desired-future-conditions tracking table, 2008–2025, with the
GMA 9 modelled available groundwater and the District's permitted-plus-
exempt demand) is read into the DFC family's district-tracking store in the
section after this one.

| document | what | into | carried |
|---|---|---|---|
| Historic Permit and Production Totals chart | under its bars, a row per year 2003–2025 of the number of permits, the total permitted amount and the total pumped (acre-feet) | `district_production.json` (`read_headwaters`) | 23 years of `permitted_af` (with the permit count) and `reported_production_af` ('Total Pumped', the metering basis not stated on the chart; the annual report calls the same figure 'Permitted Production', so exempt wells are not in it) |
| Annual Groundwater Report for Year 2025 | permitted volume and permitted production by aquifer (Middle Trinity, Lower Trinity) in gallons and acre-feet; TWDB's 2020 estimate of exempt-well demand; 359 permitted and an estimated 6,801 exempt wells; 246 permits by use (public water supply 151, agriculture 77, commercial 18) | `district_production.json` | aquifer rows under `permitted_af` and `reported_production_af`, the exempt estimate under `estimated_exempt_use_af` (method: TWDB's estimate, not a District measurement), the gallons beside each; checks: parts sum to totals (within 1 af), gallons agree with acre-feet at 325,851, the 2025 totals equal the chart's, the permit count equals the chart's |
| Edwards, Middle Trinity and (from the correction below) Lower Trinity Monitor Wells (history sheets) | wells as columns (state well number, name, elevation, pump in well, aquifer code, total depth, GPS) and a row per month of (measure date, static level above sea level): 14 Edwards wells since 2006, 20 Middle Trinity wells since 1966 | `district_water_levels.json` (source `hgcd_monitor_wells`) | a year row per well: the median of the months read (count, first and last month), depth to water as the sheet's surface elevation minus the level; 6,833 monthly readings folded to 752 year rows; a cell dated after today or a level at or above the surface is a mistyped cell and is skipped and counted (13) |
| Headwaters Monthly Observation Wells (Aug 2026) | 43 Trinity/Ellenburger and 12 Edwards wells: state well number, PIN, name/location, precinct, aquifer letter, surface elevation, the current level, depth to water, the change from the previous month, the measure date and the method | `district_water_levels.json` | the current month's reading with the District's method (electric line, sonic, satellite recorder) on every well; 26 wells only the monthly table lists get a one-reading series; coordinates from the sheets' GPS (33 wells) or TWDB's GWDB by state well number (27), the row saying which |

Dropped: the well names and locations (ranch and family names) and the
District's PIN. What a parcel in Kerr County is told: "Headwaters GCD's own
monthly-read monitor well 5643802 (Edwards), 0.5 mi away, read depth to
water 209.3 ft in 2011 (the median of 7 monthly readings) and 202.0 ft in
2026 (one reading, 2026-08, electric line) — the water table there rose
7.3 ft between those two years; across the District's 14 Edwards wells in
Kerr County the median change 2006–2026 is +2.4 ft of depth to water … A
year's median is the middle of that well's monthly static levels as the
District's sheet prints them (depth from the sheet's surface elevation),
not a measurement on a named day"; and, on the district line, "the
district's own Historic Permit and Production Totals chart states 4,153
acre-feet produced in 2025 … against 10,127 acre-feet permitted the same
year — 41% of the permitted total, which is a fact about permits and
reports, not unused water; reported production 2003–2025 ran from 2,233
(2003) to 4,858 (2011) acre-feet, median 3,929". The DFC tracking table
is read in the next section.


## Headwaters GCD: the Lower Trinity history sheet, and every cell under its own well's column (2026-09-22, later still)

The Water Data page links a fourth levels PDF the earlier read missed —
'Historical - Lower Trinity Monitor Well Water Levels' (11 pages, 5 wells,
monthly static levels since 1998, no row of which has every cell filled) —
and reading it exposed a defect in how the first two sheets were read.
Batch 16 matched a sheet's attribute line (elevation, aquifer code, total
depth, GPS) by pattern and assigned the matches to the wells BY INDEX from
the left, so one cell the pattern did not match shifted every later well
on the page by one: the Middle Trinity sheet's first GPS is printed
'99 056 45.6' (a three-digit minute), so nineteen wells' coordinates came
out one well to the left; 'TD 410 FT' and 'TD 207.3 ft' on the Edwards
sheet shifted five depths; two aquifer codes moved. And a month row with a
blank cell (the Lower Trinity sheet has no other kind; 4 Edwards and 24
Middle Trinity rows) was skipped whole.

`hgcd_history_sheets` now assigns EVERY cell to the well whose column it
sits under — the column being the position of the state well number that
heads it. A complete month row (1 + 2n tokens) is read by index as
before; a row with blank cells is read by the position of each level
against the level columns learnt from a complete row on the page, or the
header's well columns where the page has none. A reading stays keyed by
the well's own measure date (the column is headed 'Measure Date'; the
'Jun-31' row carries 'Jun-16' cells); where two cells of one well claim
the same measure date, the one whose row label agrees keeps the key and
the other is placed under its row label and counted (89 on the Edwards
sheet, which reprints rows under a later label; 24 Middle Trinity; 4
Lower Trinity), and where neither or both agree the first is kept and the
conflict counted (17 Edwards). A GPS with a three-digit minute is refused
and counted (99°05' and 99°56' cannot be told apart) and TWDB's GWDB places
that well by state well number.

What changed in the store: 61 wells (was 60; one Lower Trinity well,
6908103, 1998–2005, is on no other list, and 5662417 is on both Trinity
sheets, its `history_sheets` saying so); 827 year rows (was 752) from
7,751 monthly readings (was 6,833); 13 wells' coordinates corrected (11
Middle Trinity wells shifted back to their own columns; 5664711 now placed
by the GWDB; two Edwards wells' GPS and depths corrected); 7 depths and 5
aquifer codes corrected; a fourth Kerr County roll-up (Lower Trinity, 4
wells, 1998–2026). Every count is on the source record (`sheets.<name>`:
rows complete, rows read by position, cells rekeyed, duplicates identical
and conflicting, the three-digit minute) and `cells_read_by_column`
records the correction. Tests: the committed counts, the corrected
positions (5663305 at the District's own GPS, 5664711 from the GWDB,
6908705, the 207.3 ft and 410 ft depths, the 218HNSL code), the Lower
Trinity rows, and the reader on a fixture sheet carrying each of the
five faults.

## Three more districts' rainfall tables: Hickory UWCD, South Plains UWCD, Glasscock GCD (2026-09-22, later still)

A crawl of the 101 district websites for rainfall links found four; Cow
Creek's was read first (below) and the other three now. Hickory UWCD's
Rainfall page links two PDF tables — 'Rainfall Records for McCulloch
County from 1888 to 2020' (which runs to 2025; 137 years, 17 months printed
'Trace', the District's own Maximum/Minimum/Average rows kept as printed)
and a San Saba County table (file 'SANSABA100YEARS', 1917–2024, 108 years);
neither names a station. South Plains UWCD's Rainfall Monitoring page links
'Historic Rainfall Data' — 'Rainfall Record--Brownfield, TX', 'Source:
National Weather Service', 1916–2025: 'T' marks a trace (14 months, kept
as 0.00 in and listed, never a blank), 1922 is printed 'NO RECORD AVAILABLE
FOR 1922' and kept as a note row, and the District's printed annuals for
2022 and 2023 differ from the sum of their months (both kept). Glasscock
GCD's Rainfall Data page links 'Historical rainfall Data 1912-2018' — a
spreadsheet printed across page pairs (January–August on the left pages,
September–December and the total on the right), read from pdftotext's
word boxes: the right half of each row found at the same height, columns
by the right-edge clusters of the page's numbers; rows the document stars
are '*AVERAGE RAINFALL FROM DISTRICT RAIN GAUGE NETWORK' (1996 on) and the
rest a single record the document does not name; 'NO RAIN DATA FOR BLANK
AREAS' (15 years with a blank month, left out of the statistics); May
2013 prints '2021', kept as printed and the year left out as implausible;
1996–1998 are printed twice, once under each source, kept under each.
`build_district_rainfall.py` gains the two layouts (parse_rows,
parse_split_columns); traces are explicit everywhere ('T' or 'Trace'),
and the statistics run over usable years overall and per source. The
store: 4 districts, 5 counties, 599 year rows. The rainfall line for a
Terry County parcel: "South Plains UWCD's own rainfall table for Terry
County (the 'Historic Rainfall Data' PDF its website publishes, headed
'Rainfall Record--Brownfield, TX', read 2026-09-22) runs 1916–2025 from the
National Weather Service's record at Brownfield, as the District's own
header says … 2025 totalled 12.80 in against a median of 16.72 in over 109
usable years (1916–2025); the driest year on the table 2011 (4.84 in) and
the wettest 2004 (37.35 in); the table's own gaps: 1 year printed with a
note instead of figures (1922: 'NO RECORD AVAILABLE FOR 1922'); 14 months
printed as a trace (rain too little to measure, counted as 0.00 in) …".
Not read: Glasscock's per-year rainfall calendars (2016–2021), which list
the District's gauges by their observers' names; South Plains' '2026
Totals', a scanned image.

## Cow Creek GCD: its annual report's pumped-versus-permitted figures and its rainfall table (2026-09-22, later still)

The District's website links one annual report — the Staff's Annual
Report to the Board for FY 2024–2025 — and, on its Education → Resources
page, a 'Rainfall Data' CSV (and PDF). `build_district_production.py`
gains `read_cow_creek`: under 'Operating Permits for Non-exempt wells' the
report prints, as of October 1, 2025, 127 wells with active operating
permits and their combined 4,378.09 acre-feet of 'available production per
year' (a permitted total), the fiscal year's 'actual production from these
permitted wells' — 1,513.08 acre-feet, 34.56% (the printed share checked
against the two figures: it matches) — and, in sentences, FY 2023–24's
1,400.02 and FY 2022–23's 1,625.01 acre-feet. A year is the fiscal year's
ENDING year (October–September); the two prior years are stated in the
FY 2024–25 report (`stated_in_report_year`). Exempt wells — the District
registers about 9,400 wells, about 8,800 active — sit outside every
figure. The store: 11 districts, 108 district-years. What a Kendall County
parcel is told, on the groundwater line: "the district's own Annual Report
… states 1,513 acre-feet produced in 2025 … against 4,378 acre-feet
permitted the same year — 35% of the permitted total, which is a fact about
permits and reports, not unused water; reported production 2023–2025 ran
from 1,400 (2024) to 1,625 (2023) acre-feet".

The rainfall table (`build_district_rainfall.py` →
`data/water/district_rainfall.json`): Kendall County month by month from
1893, the District's own two notes naming the sources — the National
Weather Service station index 41-0902-06 at Boerne, and from June 2011 the
average of the CoCoRaHS volunteer stations in Kendall County. Every month
carries which source it falls in; a blank month is null, never zero; the
annual AS PRINTED sits beside the sum of the months (1992's printed 64.17
is half an inch above its months, both kept; 2026's 'Annual' is eight
months' rain and the year is not complete); the District's 'Average' row
(33.32) is the mean of every printed annual including the partial year,
and the figure rendered is the mean over complete years (33.34). The
rainfall line, after the PRISM normals: "Cow Creek Groundwater Conservation
District's own rainfall table for Kendall County … runs 1893–2026 from one
National Weather Service cooperative station at Boerne … (January 1893 to
May 2011) and then the average of the CoCoRaHS volunteer rain stations in
Kendall County … (June 2011 to August 2026) — the District's own notes name
both, and no statistic here blends them: 2025 totalled 29.55 in against a
median of 32.43 in over 133 complete years (1893–2025); the driest year on
the table 1954 (10.29 in) and the wettest 1992 (64.17 in); 2026 holds 8
months so far, 30.67 in (a partial year, not an annual total) … a county's
rainfall context, not rain at this parcel, not a recharge estimate and
nothing about water under it".

## Coastal Plains GCD: its monitor-well report, the PDF its Well Data page links (2026-09-22, later still)

The District's Well Data page (coastalplainsgcd.com/well-data) links
'View the Monitor Well Report' — a ten-page PDF (February 2025) laying
its monitor wells out one block each: the District's report number, a
name line with casing (in), depth (ft) and slotting, two degrees-minutes-
seconds lines, a TWDB grid cell, a state well number on one well, and
under that the monthly readings as dates lines with a values line beneath
each. `build_district_water_levels.py` gains the source `cpgcd`: the value
under each date is matched BY COLUMN (a blank cell is a month with no
reading, counted; a page break does not end a well and a well can start
mid-page). 11 wells, 1,646 monthly depths to water 2005–2025, 156 year
rows (the year's median with the month count; every dated reading kept
under `measurements`); nine wells positioned by the report's own
coordinates (county by point in the county polygons: Matagorda, the
District's own county), two listed without a position or a number. The
well's name (an owner's, a company's or a place's) and the two gate codes
printed on the report are dropped at the block; the report's number is
kept and the well is named by it. What a Matagorda County parcel is told,
through the nearest-well clause: "Coastal Plains GCD's own monthly-read
monitor well #2 in the District's report (Gulf Coast), 0.5 mi away, read
depth to water 29.9 ft in 2008 (the median of 6 monthly readings) and
36.8 ft in 2025 (one reading, 2025-01-01) — the water table there fell
6.8 ft between those two years; across the District's 9 Gulf Coast wells
in Matagorda County the median change 2005–2025 is +1.7 ft of depth to
water (5 deeper, 4 shallower) … A year's median is the middle of that
well's monthly depths to water as the District's report prints them, not
a measurement on a named day". The District's production (2005–2023) has
been in the production store since batch 7; this is its levels network.

## Brazos Valley GCD: its own water-level files, read from the file browser on its website (2026-09-22, later still)

Batch 10 listed BrazosValleyGCD's Halff service as not read (no public page
loads it) and that is still so. But the District's own website carries a
File Browser (brazosvalleygcd.org/files) and, in it, the District's own
water-level publications: a 2020–21 measurements workbook (category 199,
'Water Levels Measurements | All Aquifers | September 1, 2020 - November 4,
2021': 628 rows — measurer, owner, measure date, permit id, well name,
aquifer, county, monitoring role, depth) and, for 2022, 2023, 2024 and 2025,
eight zips a year (one per aquifer: Brazos River Alluvium, Hooper, Simsboro,
Calvert Bluff, Carrizo, Queen City, Sparta, Yegua-Jackson) of screenshots
of the District's dashboard, one per monitoring well, each carrying a chart
and a measurement table (date, method, measurement source, pumping status,
depth to water; the 2022–23 layout adds a half-mile-wells flag). Five of
the 2022 files are PDFs whose text layer is garbled; they are rasterised
and read like the images.

`build_district_water_levels.py` gains the source `bvgcd`: the workbook
read with openpyxl, the 783 screenshots read by tesseract at build time
(the title band for the well id, the table band for the rows; a whole-
screen capture's title sits lower and is read from a deeper band; the
2022–23 files also carry the id in their names), cached under
`data/water/raw/bvgcd/` (gitignored). Every OCR'd row the workbook also
holds is checked against it: 1,313 rows agree, 0 disagree. A depth read
without its decimal point (56) is resolved by the workbook (10) or by the
well's own range (45) or dropped and counted (1); two screenshots reading
one well-date differently (20) keep the value nearer the well's median and
record the pair; a table paginated past its first page (227 screenshots)
is read for the page shown and the record says so; 9 screenshots carry no
row and 1 no readable id. The result: 221 wells (157 in the workbook, 64
only in screenshots; 50 the workbook flags as DFC monitoring wells), 3,464
dated readings 1992–2025, 1,387 year rows, 21 county × aquifer roll-ups
(Robertson 86 wells, Brazos 67, Falls 3, Limestone 1; 64 with no county).
Retention: the measurer's name, the owner, the well's name, the staff names
in 'Measurement Source' and the District's permit-style well id are all
dropped — a well stands under an opaque key with its id class (BVR, BVHU,
BVGO, BVDO, BVOP, BVNP, FCMW, LCMW, as the District prefixes it, the meaning
not published) — and the store's retention test looks for the ids and the
names it must not find.

The District publishes NO POSITION for these wells. So they never reach a
parcel as a nearest well; `districtlevels.county_clause` renders the
county's roll-up on the groundwater line for a parcel whose district and
county match, the parcel's aquifer first (TWDB's Carrizo-Wilcox mapped to
the four formations the District files separately): "Brazos Valley GCD's
own monitoring-well measurements — its 2020–21 workbook and its 2022–2025
dashboard screenshots (3,464 dated readings at 221 wells, 1992–2025; read
2026-09-22) — in Robertson County: for the aquifer mapped here
(Carrizo-Wilcox, whose formations the District files separately): 15
Calvert Bluff wells measured 2008–2025, median change +3.3 ft of depth to
water (10 deeper, 5 shallower); … 35 Simsboro wells measured 2005–2025,
median change +10.7 ft of depth to water (33 deeper, 2 shallower) · other
aquifers the District measures in the county: … The District publishes no
position for these wells, so this is the county's roll-up over its own
network, not a reading at any well near this parcel; a year's figure is
the median of the District's dated readings, and a change in depth to
water is not the water table under this parcel, not a yield and not a
pumping figure". A district with located wells (Headwaters) is never
rendered this way, and a county outside the District gets nothing.

The District's Halff register stays not read (no public page loads it),
and its request letter keeps asking for the register and permitted
volumes; the water-level files answer nothing the letter asks.

## Headwaters GCD: its own DFC tracking report beside the adopted condition (2026-09-22, later)

The sixth PDF on the District's Water Data page ('Download the DFC
monitoring well tracking report here.') is a one-page table, 'HGCD Desired
Future Conditions Tracking Report 2008 thru 2025', read by
`build_dfc_district_tracking.py` into `data/water/dfc_district_tracking.json`
— a store of the DFC family (beside `dfc_2021.json`, the adopted
conditions, and the MAG summary in `data/mag`), because it is the
District's own statement about the condition and not TWDB's. It prints
four kinds of figure and the store keeps them apart:

| kind | what the table prints | stored as |
|---|---|---|
| the District's targets | 'Gam Task 10-005 Scenario 6 DFC for MT' -56.8 ft and 'DFC for LT' -58.2 ft, the same every year | `targets`: value, units, sign, baseline 2008, scope (the District's Middle and Lower Trinity DFC monitor wells, drilled by HGCD), the basis as printed, and their relation to the adopted condition — GMA 9 adopted, on 2021-11-15, approximately 30 ft of average drawdown through 2060 from 2008 levels THROUGHOUT GMA 9, consistent with Scenario 6 of GAM Task 10-005; the District's two figures are its own district-scale reading of that scenario, printed by the District and by neither TWDB's summary nor the explanatory report's summary rows |
| observed | the yearly average of each group of monitor wells and its 'drawdown compared to 2008' | `observed`: a row per year 2008–2025, the averages AS PRINTED (the table labels no unit; the District's history sheets print static levels in feet above sea level and the averages fall in that range — recorded as a reading, not asserted) and the drawdown in feet, negative = below the 2008 average. Middle Trinity: -12 to +10 ft, -5 in 2025; Lower Trinity: -40 to +10 ft, -27 in 2025, which the table notes 'are influenced by the City of Kerrville ASR Wells' |
| the MAG the District applies | 15,952 (2008–09), 16,435 (2010–14), 14,918 (2015–25) acre-feet; footnote '*GAM Run 21-014 MAG - Updated 12/8/2022' | `mag_comparison.mag_af` with `mag_basis` — the footnoted run for the current figure, 'not stated by the table' for the earlier ones |
| the District's own comparison | 'Total Current Demand — Permitted plus Exempt' ('**Totals Provided from the HGCD Annual Groundwater Report', printed negative) and 'Acre Feet left to Permit' | `mag_comparison.demand_permitted_plus_exempt_af` (the printed sign kept in `demand_as_printed`) and `left_to_permit_af`: 11,470 and 4,482 in 2008, 12,942 and 1,976 in 2025 — the District's interpretation, quoted as its own; its statement of method ('The District will evaluate annually the volume of water permitted by the District and the Exempt pumping estimates provided by the Texas Water Development Board, and compare the total volume to the MAG') is kept under `notes` |

Checks recorded on the document (`checks`): every year's drawdown equals
its average minus 2008's (both aquifers, no exceptions); every year's
'left to permit' equals its MAG minus its demand; the year printed in the
level block equals the year in the MAG block; the 2025 demand equals the
production store's permitted volume (10,127 af) plus TWDB's exempt
estimate (2,815 af) exactly; and demand minus the chart's permitted volume
— a DERIVATION, labelled as one — gives the exempt estimate the District
applied each year (1,742 af in 2008, 2,815 from 2020). The District's MAG
(14,918 af) is set beside the sum of Kerr County's four Trinity rows in
TWDB's own 2021 MAG summary (14,845 af for 2030, GAM Run 21-014): 73 af
apart, the District's figure carrying an update date TWDB's posting does
not, and the two are recorded side by side, not reconciled. Linkage is by
identifiers: GMA 9; `dfc_2021.json`'s GMA 9 Trinity record; the area-wide
key `gma_9_trinity`; `gcd_counties.json`'s HEADWATERS GCD (99.9% of the
District in Kerr County by its own boundary); `data/mag`; the production
and levels stores. The document's URL, bytes, sha256, Last-Modified and
retrieval date are on the record; it carries no well identifier, holder or
person.

What a parcel in Kerr County is told, after the adopted condition on the
desired-future-conditions line (`dfctracking.py`): "Headwaters GCD's own
HGCD Desired Future Conditions Tracking Report 2008 thru 2025 (one page on
its Water Data page, read 2026-09-22) tracks the condition itself: its
Middle Trinity DFC monitor wells' yearly average stood 5 ft below the 2008
average in 2025 (range -12 to +10 ft over 2008–2025) against the District's
DFC figure of -56.8 ft for the Middle Trinity (Gam Task 10-005 Scenario 6
DFC for MT); its Lower Trinity DFC monitor wells' yearly average stood 27 ft
below … against … -58.2 ft … — Lower Trinity Levels are influenced by the
City of Kerrville ASR Wells, the District notes; it sets the modelled
available groundwater it applies (14,918 acre-feet a year, GAM Run 21-014
MAG - Updated 12/8/2022) beside its permitted-plus-exempt demand of 12,942
acre-feet in 2025 (1,976 acre-feet 'left to permit' by its own arithmetic,
from 4,482 in 2008; the demand is its permitted volume plus TWDB's
exempt-use ESTIMATE …) … — the District's own district-wide comparison of
modelled-scenario figures, yearly monitor-well averages and a planning
quantity: the averages are the District's, over its DFC wells, not a level
at any well near this parcel; the MAG and 'left to permit' are
district-wide planning figures, not an entitlement, a share or a permit for
this tract". The clause reaches a parcel by its district (parcel.gcd, any
spelling the stores use) or, the District being one county by its own
boundary, by Kerr County; a district that only crosses a county is never
reached by the county.

## Gonzales County UWCD: the map page its website now links (2026-09-22, later)

Batch 10 listed GonzalesUWCD_Wells_PROD as not read: no public page of the
District's loaded it and no layer was labelled Public. A re-probe of the
four districts in that position found the District's own website
(gcuwcd.org) now linking gcuwcd.halff.com/Map/Public, whose page loads
layers 0–8 of that service. Its 'Wells For Search' layer (5,964 rows, the
decoded words for type, status, aquifer, county and use) is read into the
register store as source `gonzales`, like the other Halff-hosted
districts; owner, operator, driller, address, parcel and name fields are
dropped at the row. The service's 'Wells with Water Levels' (16,438) and
'Wells with Water Quality' (3,590) layers carry ids and positions only —
the readings behind the dashboard's charts are not served — and are not
read; its 'Permitted Wells' layer (85 rows: ids and a permit id) carries
no volume. Brazos Valley, Hemphill and Presidio still link no public page
and stay listed as not read.

## A crawled page's label names no one (2026-11-13)

The fee-document and permit-register crawlers record each page they follow
with the label of the link they followed it by, as its `role`. On
2026-11-13 a narrowed look at Brazos Valley GCD's site followed a board
member's page linked by the member's name alone. That look went to scratch,
not to the store, and no person's name is to be stored. The held roles also
carried permit holders' and firms' names in labels such as "Permit
Reporting - …", which a register's holder rule keeps out of the stores.

Both crawlers now store `page_role(label)` (in `build_district_rule_docs.py`,
beside their shared helpers). It keeps a label only where the label carries
a word for a section of a site (fees, rules, permits, meetings, forms and
the like). It also needs no two adjacent capitalised words without such a
word, and no title such as Director or President before a capitalised word
without one. Any other label is stored as `linked`. A section's own name can
be lost that way ("San Angelo Wellfield", "Learn More"), and that is the
cost chosen. The 585 held roles in `district_fee_docs.json` and the 322 in
`district_permit_registers.json` were passed through the same function: 28
and 25 are now `linked`, and nothing else in either store moved. The ETL
suite holds the function on made-up names and every held role to it.

## Not done

- **Reading the remaining production reports.** Seven districts' reports or
  dashboards are datasets (above); the scans are read (see "Read after
  OCR"); the rest print fees, forms or per-capita text where the crawler saw
  a figure.
- **The register store's undecoded codes** (Middle Pecos aquifer codes 27,
  30 and 32, status codes 3, 4 and 17, four pump-type codes): no public layer
  names them; they stay codes until the District is asked or a layer does.
- **Kinney's actual readings**: the DRAFT view carries no reading; the
  District remains on the request queue. Prairielands' own register is now
  read from its dashboard's service.
- **The five Halff-hosted services with no public page or Public label**
  (Brazos Valley, Hemphill, Presidio, GMA 4; Gonzales was read on 2026-09-22 once its website linked a public map page): listed as not read;
  re-checked for a public page each quarter, and the districts asked.
- **The two districts behind a login or without a public well service**
  (Blanco-Pedernales, Middle Trinity): to be asked, not worked around.
- **HGSD's and FBSD's permitted allocations by regulatory area**: the
  registers above carry no volume; the Annual Groundwater Report states use
  only; the permit database is not a published dataset. To be asked.
