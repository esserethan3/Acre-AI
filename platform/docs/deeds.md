# Deed records and recorded ownership history

What ACRE holds about a parcel's deeds, where each piece came from, what it is
allowed to say, and what it is not. The counts live in
[deeds-coverage.md](deeds-coverage.md) (generated) and the 254-county clerk
registry in [deeds-registry.md](deeds-registry.md) (generated).

## Three kinds of record, kept apart

1. **A CAD-reported deed reference** — what the appraisal district typed
   beside the account: an instrument number, a film code or a volume and page,
   a date the district calls its sale date, deed date or recorded date.
   `platform/etl/deeds_refs.py` gathers these into
   `cad_local/<County>.deeds.json` with every raw value preserved (leading
   zeros, punctuation, the district's own date form). The record is labelled
   **CAD-reported, unchecked against the clerk** in its own metadata.
2. **A clerk index row** — the county clerk's own index entry for a recorded
   instrument: file number, file date, instrument type code, volume/page,
   grantors, grantees, legal-description fields, page count, film code.
   `platform/etl/deeds_clerk.py --acquire` retrieves these one file number at
   a time from a search the clerk publishes for that purpose (Harris today),
   stores the raw page under `cad_local/raw/deeds/<county>/index/` and the
   parsed row in `cad_local/<County>.instruments.json`. A row is a
   county-level record first; a parcel match is never a condition of keeping it.
3. **A recorded ownership event** — what a clerk row supports once it is
   matched to a parcel: `platform/etl/deeds_history.py` matches by the
   county-scoped instrument number the district printed and the clerk indexed,
   corroborates with the clerk's legal-description fields against the
   district's legal text (agreement, disagreement or nothing to compare — all
   three kept), and classifies the instrument by the clerk's own type
   vocabulary (`data/deeds/instrument_types.yaml`). Only a conveyance-class
   instrument is a transfer. A deed of trust, a lien, a release, an assignment,
   an easement, a lease, an affidavit or a probate filing never moves title here.

`platform/bulk/deeds_bulk.py` stamps the parcel (`parcel.deed_refs`,
`parcel.deed_ref_latest`, `parcel.deed_ref_latest_id`, `parcel.deed_index_rows`,
`parcel.deed_transfers`, `parcel.deed_history_note`, …; the full list is in
[site-fields.md](site-fields.md)), and `sitelines.deeds_line` renders them on the
site page's commercial section and in the memo. The line calls a district's
reference a reference, names the district's own word for its date, asserts a
conveyance only from a matched clerk row, and ends with the sentence that it is
not a title opinion or a statement of current ownership.

## What the existing data carried (audit, 2026-09-18)

The county files (StratMap-derived) carry no deed fields at all; the
district exports the tax-roll sweep imported do, in five of the fourteen
formats it reads:

| Export format | Counties imported | Deed fields | Notes |
|---|---:|---|---|
| HCAD CAMA (Harris) | 1 | `deeds.txt`: acct, dos (date of sale), clerk_yr, clerk_id, deed_id; `parcel_tieback.txt`; `real_acct.txt` legal lines and new-owner date | 2,447,451 references over 1,079,967 accounts; clerk_id is the clerk's file number (RP-YYYY-NNNNNN, 1.06 M) or a seven-character film code (1.35 M); deed_id is the district's own sequence, measured NOT to be a chronology |
| TAD PropertyData (Tarrant) | 1 | Deed_Date, Deed_Book, Deed_Page per account | 677,149 dated references on real and commercial accounts; volume/page only on 93,903 (older instruments); placeholders `0000000` and `12-31-1900` |
| PACS tab (Bastrop, Bell, Johnson, Smith) | 4 | `externalsale.tab` (instr_cd, sale_date, or_book, or_page, instr_num, grantor, grantee); `externalnal.tab` RECD DATE / INSTRUMENT NUM; `externallegal.tab` | Bell's export carries no id the county file holds; its rows join by the one-to-one legal line, as the tax-roll import does |
| PACS fixed width (49 counties, Travis among them) | 49 | deed_book_id, deed_book_page, deed_dt (MMDDYYYY), deed_num, legal_desc | sampled on Kenedy: 36% of the first 397 records carry a deed reference; cut at the positions of the layout version the export's own header names ("The PACS layouts" below) |
| Property Data Export (Fort Bend) | 1 | Sales table: DeedDate, SaleDate, InstrumentNumber, Book, Page, PrevOwnerName, InstrumentType, DeedType | 918,380 references |
| Property Data Export on the district's own portal (Williamson) | 1 | the same Sales table, published as "Sale - PropertyDataExport" on data.wcad.org | 659,635 references over 271,404 parcels; paged off the portal's own API, nothing downloaded ("Williamson's portal" below) |
| True Automation web export (Hood, Midland) | 2 | `export_websale.txt`: websale_dt, websale_deeddate, deedvol, deedpage, grantor, instrument | keyed by websale_id = webprop_id |
| Orion bundle (Orange) | 1 | the Property Data Export beside the Orion export: the same Sales table Fort Bend posts | the bundle wraps each table in its own zip, so the Sales table is found by the columns it carries rather than by a path ("The Orion bundle" below) |
| DCAD's own export (Dallas) | 1 | ACCOUNT_INFO.CSV: DEED_TXFR_DATE, and the instrument number and deed date the district prints inside its legal lines | the host answers 200 to a range request, so the 198 MB zip is downloaded whole and its 337 MB member streamed out of it, never extracted ("Dallas" below) |
| parcel layer with appraisal columns, DBF (Collin) | 1 | `deed_book_`, `deed_book1`, `deed_num`, `deed_dt`, `deed_type_` per account | the PACS property table under ArcGIS's ten-character field names; 428,102 references over 436,614 accounts, read out of a 169 MB zip whose 1.5 GB table never lands on disk ("Collin" below) |
| GIS parcel layer, DBF (DeWitt, Freestone) | 2 | DeWitt: `FILE_NUMBE`, `DEED`, `DEED_DATE`; Freestone: `Volume`, `Page`, `Deed_Date`, `Sale_Date` | the mapping department's parcel shapefile, published beside a certified-roll CSV that carries no deed column; 32,854 references over 32,461 parcels ("The certified-roll districts, surveyed" below) |
| certified-roll CSV (63 whose roll imported and whose deeds are still unfound), WCAD, XLSX (Ector), SWDS (Sabine), PACS report (Grimes), PACS CSV (Garza) | 67 | none read | the certified-roll CSV prints no deed column; all 66 of those districts' own Data Records pages were read on 2026-09-19 and only DeWitt's and Freestone's parcel shapefiles carry a deed column. WCAD's open-data Property export carries none either, but the same portal publishes the vendor's Sales table, which does |

Party names the district printed on a sale row (grantor, grantee, previous
owner) are kept under private keys in the gitignored `cad_local` files and
never rendered; they are held apart from the CAD owner and from the parties a
clerk's row names.

## The PACS layouts (2026-09-18, second pass)

Twelve PACS fixed-width exports read zero rows on the first pass: the reader
cut every record at the 8.0.33 layout's positions and skipped any record
shorter than that layout's 9,659 characters, and Bee's records are 9,247.
The export itself says why. `APPRAISAL_HEADER.TXT`, one 244-character record
every PACS export carries, prints the export's own layout version at columns
175–184 ("Export Version — Export OCX version number", in the vendor's layout
document): **8.0.0.30** for Bee, Caldwell, Delta, Galveston, Mitchell,
Shackelford, Titus, Victoria, Wilson and Yoakum; **8.0.0.31** for Kimble;
**8.0.0.22** for Hudspeth (a 2020 export). And three of the zips carry the
vendor's own layout document beside the data: Galveston's and Victoria's
"Appraisal Export Layout - 8.0.30.xlsx" (the same field table, one
description word apart) and Bee's "Appraisal Export Layout - 8.0.31.xlsx"
with the vendor's "Layout Changes 8_0_31" letter. Hudspeth's zip carries no
layout, but the vendor's 8.0.22 document is published as a PDF by another
district (Brazos CAD) — the layout belongs to the version, not to the
district, and its record length of 8,997 characters is exactly the length of
every record in Hudspeth's file.

`platform/etl/pacs_layout.py` converts those documents — the spreadsheet, or
the PDF through `pdftotext -layout` — to
`data/taxroll/pacs_appraisal_info_<version>.json`, the shape the tax-roll
importer already cut 8.0.33 by. It checks each table contiguous end to end
(a gap between two fields is refused, and that check is what caught the
vendor's own `filler` datatype in the PDF) and it MEASURES what the versions
share rather than assuming it. The four layouts held keep **one field grid**:
every (start, length) span of an older version is a span of the newer one at
the same place, and everything the newer one adds begins past the older's
record length. 8.0.31 appends one field to 8.0.30 (`pp_late_freeport_val` at
column 9,248, exactly what the change letter says) and 8.0.33 appends 29 to
8.0.31 — both purely append-only. 8.0.22 → 8.0.30 is the case that is not:
the vendor retired eleven named fields to `filler` and renamed four (`dis_*`
→ `dstr_*`) **in place**, added eighteen past the end, and moved nothing.
Their record lengths — 8,997, 9,247, 9,262, 9,659 — are the lengths of the
records in the exports whose headers name them.

All 22 fields the deeds reader and the tax-roll importer cut (prop_id,
geo_id, the type and year, the values, the exemption flags, the legal lines,
deed_book_id, deed_book_page, deed_dt, deed_num) answer the SAME span in all
four versions, the furthest ending at column 5,407 — well inside 8.0.22's
8,997-character record. That is why the tax-roll stamps on these thirteen
counties, read at 8.0.33 positions on 2026-09-07, stand, and it is checked
rather than asserted (`pacs_layout.agree_on`). A record's length is not a
version key (Cameron's export says 8.0.0.33 and writes 9,922 characters,
Angelina's says 8.0.0.34 and writes 9,714: the padding past the documented
fields differs); the header is.

`deeds_refs` now reads the header first and cuts at the layout it names
(`pacs_layout.pick`): the export's own version when its document is held;
the newest OLDER layout when the export is newer than every document held,
allowed only because the held layouts are measured to keep one field grid
(Angelina's and Bandera's 8.0.0.34 exports read at 8.0.33); the default when
the export carries no header member at all (Travis's); and NO layout when the
export is older than every document held — the status is
`no_layout_for_version`, and the ledger names the document that would
unblock it, which is how Hudspeth stood until its 8.0.22 document was found.
The artifact's meta and the ledger keep what the header said (year,
supplement, office, PACS and export versions — never the operator's login)
and how the layout was chosen.

Result of the second pass — thirteen counties, 354,444 CAD-reported
references on 354,007 of 465,405 parcels (references on accounts the county
file lacks are kept under `~` keys and counted in neither figure, as on the
coverage page), all streamed, nothing on disk:

| County | Layout (the header's) | Parcels with a reference | Refs | Book/page | Deed number | Years |
|---|---|---:|---:|---:|---:|---|
| Bee | 8.0.30 | 14,234 of 23,030 (62%) | 14,234 | 9,968 | 6,443 | 1872–2026 |
| Caldwell | 8.0.30 | 23,792 of 25,577 (93%) | 23,793 | 4,317 | 21,108 | 1871–2026 |
| Delta | 8.0.30 | 5,481 of 6,102 (90%) | 5,488 | 1,640 | 3,983 | 1944–2024 |
| Galveston | 8.0.30 | 155,159 of 188,243 (82%) | 155,159 | 3,267 | 155,010 | 1907–2025 |
| Gregg | 8.0.30 | 49,738 of 76,067 (65%) | 49,924 | 4,960 | 45,985 | 1939–2025 |
| Hudspeth | 8.0.22 | 4,759 of 23,601 (20%) | 4,761 | 11,350 | 1,182 | 1974–2020 |
| Kimble | 8.0.31 | 8,502 of 9,556 (89%) | 8,584 | 5,319 | 3,823 | 1902–2025 |
| Mitchell | 8.0.30 | 7,371 of 7,829 (94%) | 7,463 | 277 | 6,549 | 1929–2024 |
| Shackelford | 8.0.30 | 3,471 of 5,030 (69%) | 3,530 | 1,212 | 3,039 | 1930–2025 |
| Titus | 8.0.30 | 17,083 of 20,370 (84%) | 17,086 | 4,416 | 13,021 | 1900–2025 |
| Victoria | 8.0.30 | 37,579 of 43,987 (85%) | 37,584 | 8,473 | 30,831 | 1918–2024 |
| Wilson | 8.0.30 | 24,283 of 28,725 (85%) | 24,283 | 10,945 | 14,921 | 1901–2024 |
| Yoakum | 8.0.30 | 2,555 of 7,288 (35%) | 2,555 | 4,154 | 41 | 1939–2024 |

With them the CAD-reported references cover **60 counties, 6,873,020
references on 4,743,027 of 5,688,789 parcels in those counties' files
(83.4%)**. Yoakum's 35% and Hudspeth's 20% are the districts' own: most of Yoakum's
records carry a volume and page and no date, and Hudspeth's 2020 export
reaches a fifth of today's parcel file. Gregg was read the same day from a
re-discovered path — its 2025/07 URL answers 404 and the district serves the
same file under `sites/24/2025/09/` — so **no PACS fixed-width export the
registry names is now unread.**

## The Orion bundle (2026-09-18)

Orange's certified-roll bundle carries seven members, and the tax-roll sweep
read its roll from the first — the vendor's Orion export. Six of the others
are the same vendor's **Property Data Export**, one zip per table, and one of
them is the Sales table whose columns Fort Bend's bundle already supplies:
RecordType, PropertyID, QuickRefID, PropertyNumber, SaleDate, DeedDate,
InstrumentNumber, Book, Page, PrevOwnerName, InstrumentType, DeedType.

The reader had been looking for `Sales/PropertyDataExport<n>.txt`, the path
Fort Bend files it under, so Orange's copy was never seen and the county was
recorded as carrying no deed fields. It now looks for the table by the
**columns it carries** — at the top level, then one zip down — and the bundle
is not unnested first, because unnesting keeps one inner zip and the Sales
table sits in a different one from the Orion export the roll came from. A
bundle with no such table is refused by name rather than read as empty.

Orange: **43,314 of 46,258 parcels (94%) carry a reference, 103,145 in all**,
37,047 a volume and page, 66,699 an instrument number kept as printed and
unverified, dated 1918–2026. The district's previous-owner name rides on the
sale row under a private key and is never rendered, as Fort Bend's does.

## Dallas (2026-09-18)

DCAD publishes its own export rather than a vendor's. `DCAD2026_CURRENT.zip`
is 198 MB and its `ACCOUNT_INFO.CSV` is 337 MB uncompressed; the host answers
**200 to a range request**, so the archive cannot be streamed and is
downloaded whole — but the member is read line by line out of the zip and is
never extracted, so the disk holds one copy and not two.

The district prints a deed-transfer date in its own column and, inside the
fourth legal line, the instrument number and deed date of the instrument it
read: `INT202000287606 DD10192020 CO-DC`. That shape was **measured before
it was trusted**, over all 827,412 rows of the 2026 file: the `INT` token is
on 482,593 rows (58.3%) and 482,478 of those are in LEGAL4; the `DD` token on
569,930 (68.9%); both on 473,444 (57.2%); 450,969 instrument numbers are
twelve digits and 29,267 eleven. Business-personal accounts (101,104 rows,
DIVISION_CD `BPP`) are not parcels and are dropped.

**The number is kept unverified.** It has the form of the county's
year-prefixed instrument number, but Dallas County's clerk search has not been
read here, so no county rule calls it a file number — only Harris's does. The
legal line it was taken out of stays private like every other district legal.

**The district's transfer date is not the deed's date.** On the district's own
rows `DEED_TXFR_DATE` runs a day or more after the `DD` date, so it is read as
`cad_transfer_date` — its own kind, with its own word on the site line — and
only where the district printed no deed date at all. It is also kept on the
record as `transfer_update_date`, beside HCAD's owner-update date, because it
is when the district moved the account and not when anything was signed.

Dallas: **641,811 of 693,556 parcels (93%) carry a reference, 680,636 in all** —
475,666 an instrument number kept as printed and unverified, 211,939 with no
identifier at all, dated 1877–2027.

## Collin (2026-09-18)

Collin CAD publishes its roll as its **parcel layer's attribute table** —
`parcels_with_appraisal_data_R5.zip`, 169 MB, whose `.dbf` is 1.5 GB
uncompressed and holds 441,279 records. The tax-roll importer had read the
appraisal columns off it since the statewide sweep; the deeds audit recorded
it as carrying "no deed column this reads", and that was wrong. The table
carries five.

**The mapping is the vendor's layout document, not the spelling.** A
shapefile's attribute names are cut to ten characters and a resulting
collision is uniquified, so `deed_book_id` and `deed_book_page` both arrive
as `deed_book_` and the second becomes `deed_book1`. Which of the two is the
volume is not read off that spelling. It is read off
`data/taxroll/pacs_appraisal_info_8.0.33.json` — the vendor's own layout,
already held for the fixed-width exports — where `deed_book_id` char(20) and
`deed_book_page` char(20) sit side by side in that order, `deed_num` is
char(50) and `deed_dt` is a date. The table carries exactly that: two
adjacent char(20) columns, the first keeping the plain truncation and the
second carrying the uniquifier, then `deed_num` char(50), which survives the
ten-character cut whole and so needs no inference at all, then the date and
the type code. The first 20,000 records are consistent with it — where the
pair is filled it reads `deed_book_ = 4219`, `deed_book1 = 2909`, a
four-digit volume and a four-digit page.

Neither of the pair is used as an identifier on its own: a reference built
from them is `book_page`, and both values are kept exactly as the district
wrote them, so the volume and the page travel together to whoever checks
them against the clerk's books.

**Nothing is downloaded.** `zipremote` reads the archive's central directory
by range request and streams the member's bytes through zlib; a new
`_ChunkRaw` adapter hands those chunks to the DBF parser as though it were a
file open on disk, one record at a time. The disk, which had 420 MB free,
was never asked for the 169 MB archive or the 1.5 GB table. That path also
found a defect in `zipremote.size()`: it took the archive's length from a
HEAD request, and Collin's file server answers HEAD with a 7,256-byte HTML
page. The length now comes from a one-byte ranged GET's own `Content-Range`
total, which is authoritative and proves in the same request that the host
honours ranges.

**The numbers are kept unverified.** They have the form of Collin County's
instrument numbers — `20070724001020630` for the older date-prefixed style,
`2024000022126` for the newer — but Collin's clerk search is the GovOS
`publicsearch.us` platform, whose robots rule disallows everything, so no
county rule here calls them file numbers. The district's word for the column
is "deed number", and that is the word recorded.

Collin: **376,674 of 387,674 parcels (97.2%) carry a reference, 428,102 in
all** — 398,908 a deed number, 24,900 a volume and page, 4,265 with no
identifier at all, 427,845 dated, 1818–2026. Read in 102 seconds.

## The eight-digit date (2026-09-18)

Collin writes its deed date as a DBF date field: eight digits, `20070716`,
year first. `iso_date` claimed in its own docstring to read both `MMDDYYYY`
and `YYYYMMDD`, and did not. The `MMDDYYYY` branch was tried first and
matched any eight digits by shape, so `20070716` was cut as month 20, failed
validation and returned "unreadable date" instead of falling through to the
branch that would have read it. **Every date that opens with its year was
unreadable**, in any export, and 19,471 of Collin's first 20,000 records
carry one.

**What it cost elsewhere was measured, not assumed.** Every county deeds file
already written was scanned for the note the failure leaves: 35,246 references
carry "unreadable date", and all but 49 are Bastrop's and Bell's literal
string `NULL`, which is not a date under either reading. The 49 are Dallas's,
eight digits each, and two of them read under the new parser (`19610110` →
1961-01-10); the other 47 are the district's own bad typing — month 00, day
92, day 38 — and stay unreadable, as they should. Dallas is not re-run for two
dates in 680,636: its host answers 200 to a range request, so the 198 MB
export would have to be downloaded whole against 387 MB of free disk. The next
Dallas refresh picks them up.

Both readings are now tried and the one that lands on a real month and day in
a year from 1800 on is taken. Exactly one can: `MMDDYYYY` needs its first two
digits to be a month, 12 at most, and `YYYYMMDD` needs them to open a year of
1800 or more, so no order has to be preferred and nothing is guessed. The
suite sweeps every month and day against both forms in three years.

## Williamson's portal (2026-09-19)

Williamson's roll is imported from WCAD's open-data portal, whose Property,
Land and Exemptions exports carry no deed column — which is why the county sat
in the "none read" row. The same portal publishes eleven other datasets, and
one of them is **"Sale - PropertyDataExport"**: the vendor's own Property Data
Export Sales table, the table read out of Fort Bend's and Orange's bundles,
with the vendor's column names intact — InstrumentNumber, Book, Page,
DeedDate, SaleDate, InstrumentType, DeedType, PropertyID, QuickRefID,
PropertyNumber, PrevOwnerName.

So the table is read the same way, through the same row builder, and only the
transport differs: `read_pde_socrata` pages the portal's `/resource/` endpoint
10,000 rows at a time, ordered by `:id` so pages neither overlap nor skip, and
stops on the first short page rather than on a count the server could move
under it. Two things were measured rather than assumed:

- A 50,000-row page came back as a truncated chunked response — 1.5 MB and
  then nothing. A half-read page would have dropped sale rows silently, so the
  page is 10,000 and a cut-off transfer is retried four times with backoff
  before the county is failed outright. Shortening a county's data is never
  the fallback.
- The portal's robots.txt disallows only the faceted `/browse` query forms and
  asks a one-second crawl delay. `/resource/` is the portal's own published
  API, the reader pauses a second between pages, and nothing signs in.

**659,635 sale rows**, 271,404 of Williamson's 282,858 parcels (96.0%),
648,420 of the references dated, 1875 to 2026. The key is the district's
QuickRefID, chosen the way every other export's key is — the column whose
values the county file's keys actually hold. 567,674 instrument numbers are
kept `unverified`: no county rule for Williamson's clerk has been read here,
so nothing calls them file numbers.

Socrata serialises a date as `2021-09-27T00:00:00.000`, which `iso_date` now
reads alongside the exports' own `7/13/2005 12:00:00 AM`; the raw string is
still what is stored beside it. The first run of this reader recorded 659,635
references with **no date at all** for exactly that reason, which is the kind
of silent hole the year range in the coverage table exists to expose.

One change reaches back: the shared row builder now keeps a Sales row's
`SaleDate` beside its `DeedDate` under `other_dates` (and uses it as the
reference's own date where the district printed no deed date), the same rule
Freestone's two date columns get. Orange was re-read and gained 10,036 dates
it had been dropping — 66,964 to 76,999. Fort Bend's Sales table prints no
sale date, so its count did not move.

## The certified-roll districts, surveyed (2026-09-19)

Sixty-six districts were imported from a certified-roll CSV, and the audit
table has said since 2026-09-18 that such a CSV prints no deed column. That
is true of the file, but it says nothing about what else the district
publishes, so all 66 of their own `/home/DataRecords` pages were read. Sixty-one
answered; five did not, and each was retried once by hand the same day:

- **Borden** and **Lampasas** run WordPress sites with no such page at all — the
  404 was the path, not the data. Their own Appraisal Rolls and Open Records
  Downloads pages were read instead: certified and preliminary roll
  spreadsheets and certified mineral roll zips, no parcel layer, no deed column.
- **Gray** likewise has no data-records page; its only GIS route is a link to
  texascountygisdata.com, a commercial vendor selling county shapefiles. That is
  a purchase, not the district's own publication, so it is recorded and not
  pursued.
- **Stonewall** answered on the retry (the first read was a connection reset),
  but its page returns navigation and a Register link — the file list is behind
  an account, which was not registered for and not worked around.
- **Hutchinson** timed out on the sweep and answered HTTP 500 on both paths on
  the retry. Its own server is erroring; there is nothing to read from here
  today.

All five are recorded in `data/deeds/sources.yaml` under
`surveyed_pages_not_read`, so two of them are settled and three are named
blockers rather than unread sources.

What the pages offer is overwhelmingly the same three things — 6,165
certified-roll PDFs, 376 certified-roll spreadsheets and 349 certified
**mineral** roll zips. None of those is a deed source: the mineral zip is an
interest roll, and the PDFs and spreadsheets are the same certified roll the
sweep already imports. **No district among the 66 publishes a PACS export or
any other bulk real-property file with a deed column.** The gap for the
remaining 64 is the district's publishing choice, not a source left unread.

Five of the 66 do publish an ESRI parcel shapefile, and a shapefile carries a
DBF attribute table, which is exactly where Collin's deed columns were found.
Each of the five tables was read over HTTP:

| District | Features | Attribute table | Deed columns |
|---|---:|---|---|
| Chambers | 38,252 | `Name`, `StatedArea`, `Parcel_CAM` | none |
| Dawson | 9,582 | `Name`, `StatedArea`, `Parcel_CAM` | none |
| Lynn | 6,859 | 22 cadastral-maintenance columns, published "AS IS No Warranties" as of 2021-06-29 | none (`Encumbranc` is a survey-maintenance flag, not a recorded encumbrance, and is not read) |
| **DeWitt** | 20,830 | 29 columns | `FILE_NUMBE`, `DEED`, `DEED_DATE` |
| **Freestone** | 24,058 | 55 columns | `Volume`, `Page`, `Deed_Date`, `Sale_Date` |

The two that carry deeds are read by `read_gis_parcels`, which picks its
columns out of the table's own field names against an alias table of names
seen in a real export — never loosely, never guessed. A layer whose table
names no deed column is refused by name, so Chambers, Dawson and Lynn come
back as "no deed column" rather than as counties with zero deeds.

Their deed source is not the file their tax roll came from, so
`data/deeds/sources.yaml` now holds a deeds-only override of format and url
per county; the tax-roll sweep keeps reading the roll from its own source.
The same file records the three cadastral-only layers under
`surveyed_no_deed_columns`, with the columns they do carry, so the negative
result is not re-derived.

**DeWitt** — 10,486 of 20,763 parcels (50.5%), 10,681 references. The
district's `FILE_NUMBE` is labelled `file_number` because that is the
district's own word for it; nothing here asserts it is the clerk's
instrument number, and the site line renders an unrecognised kind as
"identifier N (form not verified against the clerk)". `DEED` is split into
volume and page only where it is exactly `N/N` with at most one trailing
alphabetic token, which is the district's record series (OPR and DR account for 1,214 of the
1,226 in the export, with seven rarer tokens behind them) kept raw under
`series_raw`. The 491 values that do not fit — 361 bare numbers, and forms
like `556/437 LIFE ESTATE`, `297/360 - 148062` and `210/648 OPR 145860` —
are kept exactly as printed under
`book_page_raw` with a note saying so, because each could be read more than
one way and none of them will be guessed at. Two columns are deliberately
not read: `Clerk_Chg` and `Map_Last_C` are change dates whose names do not
say **which** clerk changed **what**, so neither is labelled a recording
date, and `Reason_Chg` ("OWNER CHG") is why the district edited its own
record, not an instrument type.

**Freestone** — 21,975 of 23,934 parcels (91.8%), 22,173 references. Volume
and page come from their own columns. `Deed_Date` and `Sale_Date` are
separate columns that differ on 13,791 of the 20,579 rows carrying both, so
the sale date is kept beside the deed date under `other_dates` with its own
`cad_sale_date` kind rather than replacing it or being dropped; where the
district printed a sale date and no deed date, the sale date is the
reference's date under that kind. Neither is a recording date.

Together they move the deed estate from 61 counties and 5,119,701 parcels to
**63 counties and 5,152,162 parcels** (84.2% of the 6,121,160 parcels in the
ingested counties' files), and from 7,249,694 to 7,282,156 references.

## The county clerks (registry)

`data/deeds/clerks.yaml` holds every county: the official source (the county
clerk, Local Government Code 192.001), the county's own site, the clerk page
found on it, the search portal or vendor, an access class, coverage and fee
notes where read, the last successful retrieval and the next action. It is
generated from three pieces of evidence — `data/deeds/discovery.json` (one
read of each county site and its clerk page, 2026-09-18),
`data/deeds/publicsearch_hosts.json` (which `<county>.tx.publicsearch.us`
hosts answer) and `data/deeds/clerks_verified.yaml` (what was actually seen,
by hand or by this code) — and regenerated by `deeds_clerk.py --registry`.

What was verified on 2026-09-18:

- **Harris** — the clerk's own real-property search answers a File Number
  lookup without a login; the row carries file date, type code, volume/page,
  grantor/grantee, legal-description fields, pages, film code. Images go
  through the site's copy-order flow, which this code does not touch.
  robots.txt disallows `/Forms/` only. Bulk index: an inquiry to the clerk's
  office by email (not sent). Two things measured the same day: the results
  page is a *different form* from the search page (its inputs are `txtFN`,
  `txtDateN`, … rather than `txtFileNo`, `txtFrom`, …), so a lookup built
  from the previous response submits empty criteria and returns nothing — the
  first run of 300 lookups found 1 row for that reason, and every lookup now
  fetches the form afresh (3 of 4 ordinary six-digit file numbers then
  answered). The Film Code field returned no row for HCAD's seven-digit
  `clerk_id` values (`0512340`, `0428351`), so the film-code path is
  unverified and those 1.35 M references stay unchecked.
- **Travis** — tccsearch.org answers every request from here with a
  Cloudflare managed challenge (403). Not bypassed. The clerk's fee page
  describes free watermarked online copies; a person's browser or the prepared
  records request is the route.
- **GovOS Public Search** (53 counties resolve a `<county>.tx.publicsearch.us`
  host: Bexar, Dallas, Tarrant, Collin, Denton, Williamson, Montgomery,
  Hidalgo, Cameron, Nueces, Bell, Brazos, Jefferson, Smith, Midland, …) —
  robots.txt reads `Allow: /$ / Disallow: /`: the platform permits no
  automated retrieval beyond its front page. Not automated. The prepared
  records request asks the clerk for a bulk index extract.
- **LGS Online Solutions** (nine counties) — robots.txt `Disallow: /`; the
  same treatment.
- Vendor logins (CountyFusion, Edoc, Texas Land Records registration) are not
  automated; the other vendor links found (Tyler Eagle web on tylerhost.net,
  Fidlar AVA, Kofile US Land Records i2i, Texas Online Records, County
  Government Records, county-hosted portals) are recorded as
  `vendor_unverified` with the link, to be opened by hand once and classified.
  What each of their hosts' robots rules permits was read afterwards ("What
  the vendors' rules permit" below).

### The second read (2026-09-18)

The first pass left 129 counties `unresearched`. Most of that was an entry
problem, not a county problem: the discovery starts from the website the
tax-collector directory lists, and for many small counties that is the tax
office's own domain, which links nothing about the clerk.
`deeds_clerk.py --discover --again` re-reads only those counties and adds
three things — the forms a Texas county's own site usually takes
(`co.<county>.tx.us`, `<county>county.org`, `<county>countytx.gov`,
`<county>countytexas.gov`, `<county>county.com`), one hop through a
departments or elected-officials index when the front page names no clerk,
and up to three clerk links instead of the first one. A host that refused the
first read is carried forward as refusing, not asked again. The evidence is
`data/deeds/discovery2.json`.

Of the 129: **38 turned out to publish a records search after all** — 27 a
vendor's whose terms have not been exercised, 10 a platform whose robots rule
forbids automated retrieval, 1 a vendor login — and 24 have a clerk page that
describes real-property recording and links no search at all. The remaining
67 stay `unresearched`, and each one's `site_note` says why and its
`next_action` says what would settle it: 41 found no clerk page on any of the
forms tried, so the county's own website has to be found by hand; 23 had a
clerk page read that names no real-property recording, which is more likely a
page a person has to navigate than an office that does not record; and 3
refused the first read and were not asked again, so a person's browser or the
prepared request is the route.

That moves the registry from 125 counties researched to 187:

| Access class | Before | After |
|---|---:|---:|
| vendor_unverified | 49 | 76 |
| robots_disallow | 62 | 72 |
| unresearched | 129 | 67 |
| no_online_index | — | 24 |
| vendor_login | 12 | 13 |
| public_index_search | 1 | 1 |
| browser_challenge | 1 | 1 |

`no_online_index` is a new class and a real finding rather than a gap: the
clerk's own page was read, it describes recording — "recording", "deed",
"land records", "real property" or "official public records" — and no link on
the pages read is a real-property records search. The bare word "records" is
not enough on its own, because a county clerk also records births and
marriages; the counties whose pages named only that fell back to
`unresearched` rather than be counted. For these offices there is nothing
online to read, so the next action is the prepared records request and not
another crawl.

Two smaller corrections the pass forced. A county page whose links have been
rewritten by an email-protection service pointed at the wrapper rather than
at the clerk's vendor, so the registry now unwraps that and records the real
target (Childress: LGS, not `urldefense.proofpoint.com`). And the county
clerk is kept apart from the district clerk, a different office that keeps
court papers and not land records, unless the district clerk's is the only
clerk link on the page.

### The third read: the county's own address (2026-09-19)

After the second read, 67 counties were still `unresearched`, and most of them
carried the same next action in their own record: *find the county's own
website by hand*. The reason is in the registry's own provenance — `county_site`
comes from the tax-collector directory, and for a small county the address that
directory lists is the **tax office's** domain, which links the clerk nowhere.
Two passes had been reading the wrong building.

Wikidata states an official website for 253 of the 254 counties. It is joined
here on the FIPS code the registry already carries and **never on the county's
name**, and it is treated as an address to try: a crowd-maintained link is a
lead, not evidence. Nothing enters the registry because Wikidata says it — the
address is only where the second read's own machinery starts looking, and what
is recorded is still what the county's own pages were read to say. The
crosswalk lives in `data/deeds/county_sites.json` with its source, its CC0
licence, the query that produced it and that statement in its own text.

Of the 67, 36 got a different starting address. Reading them:

| Outcome | Counties |
|---|---:|
| a records-search link found (vendor class, or robots_disallow where the host's rule forbids it) | 29 |
| clerk page names recording and links no search → `no_online_index` | 8 |
| still unresearched | 30 |

The registry moves from **187 researched of 254 to 224**: unresearched 67 → 30,
vendor_unverified 73 → 91, robots_disallow 77 → 85, no_online_index 24 → 32,
vendor_login 11 → 14. The 30 that remain are counties whose own site was read
and carried no clerk link, or whose host refused; each keeps a next action that
says which.

**A defect this pass exposed, and the reason the counts above are the second
set.** `--vendors` derived its host list only from counties in the two vendor
classes — not from `robots_disallow`. But a county is in `robots_disallow`
*because* its host's rule was read. Leaving that host out meant it was not
re-derived, its record was dropped when the file was rewritten, and the next
registry build could not find the rule that put the county there, so the county
fell back to `vendor_unverified`: **the class quietly loosening itself because
the evidence for it had gone missing.** Measured on this run: Atascosa, Cass,
Coke, Gregg and Limestone all moved out of a class their own robots rule had
put them in. Two changes close it — the host list now includes
`robots_disallow`, and a host already read successfully is carried forward with
the date it was read rather than asked again, which is also the right thing to
do with a refusal. After the fix, no county's class loosened; the only moves
are the 37 out of `unresearched`.

### What the vendors' rules permit (2026-09-18)

A records-search link found on a county page says nothing about whether this
code may read the search. `robots.txt` does, and it is the one file on a host
published to be read by an automated client, so it is the one file fetched:
`deeds_clerk.py --vendors` reads it once for each of the 70 distinct hosts
behind a vendor link, and reads nothing else on them. No search was run, no
account created, no rule bypassed. The record is
`data/deeds/vendor_robots.json`.

The rule is then applied to that county's own link, not just to the host: the
longest matching Disallow or Allow decides, as the convention has it, so a
host that forbids `/*action=search.view` blocks a link carrying that query
and leaves the rest of the site open.

- **5 hosts forbid everything** (`Disallow: /`) — Atascosa's Harris Computer
  portal, Gregg's Aumentum, Cass's own county server, two Kofile CountyFusion
  hosts. Those counties move from `vendor_unverified` to `robots_disallow`
  and get a prepared records request instead.
- **11 hosts publish a rule that does not reach the link** — county sites and
  one document marketplace whose Disallow lines cover admin and cache paths.
- **54 hosts publish no robots.txt at all** (404, 73 counties). That is
  recorded as "the host states no crawl rule", which is what it means, and
  not as permission: the vendor's own terms of use and its search fields are
  still unread, and that reading is the next action.

The registry after both passes of this day:

| Access class | First pass | Second read | Vendor rules |
|---|---:|---:|---:|
| robots_disallow | 62 | 72 | 77 |
| vendor_unverified | 49 | 76 | 73 |
| unresearched | 129 | 67 | 67 |
| no_online_index | — | 24 | 24 |
| vendor_login | 12 | 13 | 11 |
| public_index_search | 1 | 1 | 1 |
| browser_challenge | 1 | 1 | 1 |

`deeds_clerk.py --requests` prepares a Public Information Act request for a
bulk index extract under `records_requests/deeds/` for every county whose
index cannot be retrieved from here by means the site permits — a bot
challenge, a robots rule, a vendor login, or an office with no online index
at all. 113 today, up from 75. Nothing is sent by code.

### The fourth read: the site's own index of itself (2026-09-19)

Thirty counties were still unresearched after the third read, and the shape of
what was left said the remaining problem was navigation rather than absence:
sixteen had a clerk page **that had been read** and said nothing about
real-property recording, and eleven had no clerk page a crawl of the home page
and a departments page could reach. A Texas county clerk is the recorder of
real-property instruments by statute (Local Government Code 192.001), so
neither of those is plausibly an office that does not record.

A site that publishes a sitemap is publishing its own index of itself, and
declaring it in robots.txt is an invitation to read it. Of the 30, **14 declare
a sitemap** and **ten of those name a County Clerk page the third read never
reached** — mostly CivicPlus sites whose department pages hang off numeric ids
(`/181/County-Clerk`) that no link on the pages walked pointed at.

The read follows the declaration: robots.txt first for a `Sitemap:` line, the
two conventional paths only where a site declares none. Only pages the sitemap
itself lists are fetched, and only those whose path names a county clerk — the
parks page in the same sitemap is not opened, and **no URL is guessed**. Each
page is then read by the same rules as the second and third reads, so the
result merges through `merge_read` unchanged.

All ten resolved: eight to a vendor class, one to `vendor_login`, one to
`robots_disallow` once its host's rule was read. **Researched: 224 of 254 →
234.** Twenty remain: their own sites, their own addresses and their own
sitemaps have each been read and none carries a clerk link, or the host refused
and was not asked again. Each names which.

### The registry's two addresses, and three ways a re-read made the record worse (2026-09-19)

An audit of what the fourth read left behind found that the twenty counties
still unresearched were being described wrongly, in ways that all came from the
same place: a later pass overwriting what an earlier pass had established.

- **Seventeen next actions told a reader to do work already done.** They read
  *"find the county's own website by hand — the directory's address is the tax
  office's"*, which was the SECOND read's sentence. The third read had already
  replaced those addresses from Wikidata, and for sixteen of the seventeen the
  registry's address is the county's own domain. The wording table was keyed on
  the third read and fell through to the second read's sentence for everything
  else, so the fourth read reverted the third read's own finding. Each pass now
  has its own sentence and the fourth read's says what it ruled out: the
  county's address AND the sitemap that site publishes.
- **The carry-forward prefix stacked once per pass.** A refusal carried through
  four reads read *"carried forward, not asked again: carried forward, not
  asked again: carried forward, not asked again: HTTPError 403"*. The prefix is
  a fact about the record, not a count of how often it was copied.
- **Pecos's published address carried a WordPress scheduler nonce**
  (`?doing_wp_cron=1789829827.766…`, today's epoch) because the read followed a
  redirect and stored the final URL. An address that embeds a timestamp is not
  reproducible. Named transient parameters are stripped; a query string that
  carries meaning is left alone.
- **Galveston's published site was the TAX OFFICE.** The third read asked
  `galvestoncountytx.gov` and was refused; the fourth read then put
  `galcotax.com` — the address it had been handed — back over it. An address a
  pass was given is not a finding, so only one a pass reached, or one it
  actually asked, may overwrite.

### The county's own site, separated from the address the read started from (2026-09-19)

`county_site` was doing two jobs. It is the address this code STARTED from,
which for many counties came from the tax-collector directory and is the tax
office's own domain — `hctax.net` for Harris, `tax-office.traviscountytx.gov`
for Travis, `archercountytax.org` for Archer. As provenance that is right. As
an answer to "the county's website" it is wrong, and that is the question the
prepared records request asks when it prints a **County site** line above an
address to the county clerk.

38 of 254 registry addresses are on a different host from the one Wikidata
states for the county's FIPS. `deeds_clerk.py --official` reads **both**, and
records what each answered, into `data/deeds/official_sites.json`. Two rules
keep it honest:

- **Naming the county is not enough.** "Harris County Tax Office" contains
  "Harris County". An address is judged by what its host and its own page title
  call it; the seven that turned out to be the county's own site title
  themselves "*<County> County, Texas*" and carry no tax word in either.
- **Only positive evidence may replace an address.** A first version replaced
  whenever the address in hand failed to answer — and one run's connection
  resets swapped Blanco, Coleman and Lamar, three perfectly correct county
  `.gov` addresses, for different ones. A failed fetch is UNKNOWN, not wrong.
  What counts is the hostname (which needs no fetch, so it reads the same every
  run) or a page the address actually served whose title says so.

14 counties are confirmed and carry `official_site`; 10 prepared records
requests now name the county rather than its tax office. A confirmation already
earned is carried forward when a later run cannot reach the lead, for the same
reason the vendor-robots pass carries a host forward: evidence that goes
missing on rewrite is how a record quietly gets worse.

## Matching rules

- A clerk row is matched to a parcel **only** by the county-scoped instrument
  identifier the district printed and the clerk indexed (Harris: the
  RP-YYYY-NNNNNN file number; the film code path is exercised on two
  references per run and recorded). Never by a name, an address or an acreage.
- The clerk's legal-description fields are compared with the district's legal
  text for the parcel: `legal:subdivadd+block+lot` (corroborated),
  `legal:disagrees` (kept, the event is not counted), `legal:none-on-file` /
  `legal:row-has-none` (id-only). Conflicts stay on the record.
- Multi-parcel instruments: the same file number referenced by several
  district accounts links to each of them; a split or merge shows as the
  district's tieback relations (HCAD `parcel_tieback.txt`: parent, child,
  undivided-interest master) carried on the record.
- Partial interests, reservations of minerals, conveyances of water rights,
  easements and leases are recorded **only from a read document** with its
  page reference. No document image has been retrieved or read yet, so the
  `reservations` list is empty everywhere and the coverage table says so.
- Nothing claims complete title, clear title or verified current ownership.

## Storage

| What | Where | In git |
|---|---|---|
| district exports (raw, whole or the kept columns) | `cad_local/raw/deeds/<county>/` | no |
| clerk index pages (raw HTML) | `cad_local/raw/deeds/<county>/index/` | no |
| CAD-reported references per parcel | `cad_local/<County>.deeds.json` (gzip) | no |
| clerk index rows | `cad_local/<County>.instruments.json` | no |
| recorded ownership history per parcel | `cad_local/<County>.ownership.json` (gzip) | no |
| run ledger | `cad_local/.deeds.json` | no |
| PACS export layouts (8.0.30, 8.0.31, 8.0.33), converted from the vendor's spreadsheets | `data/taxroll/pacs_appraisal_info_<version>.json` | yes |
| the districts' own layout spreadsheets and change letters, as posted inside their export zips | `cad_local/src/taxroll/<County>/` | no |
| clerk registry, evidence, verified facts, instrument-type classes, coverage counts | `data/deeds/` | yes |
| prepared records requests | `records_requests/deeds/` | yes |

## Next feasible sources

1. No PACS fixed-width export in the registry is unread: the twelve
   other-layout counties and Gregg were all read on 2026-09-18 ("The PACS
   layouts" above). The next export whose layout version no document covers
   will stop at `no_layout_for_version`, and the vendor's document for that
   version — a spreadsheet inside some district's export zip, or a PDF
   another district posts, as Brazos CAD does for 8.0.22 — is what unblocks
   it (`pacs_layout.py --xlsx` / `--pdf`).
2. **Blocked, not pending:** the Dallas and Collin instrument numbers cannot
   be checked against their clerks from here. Both counties search through
   the GovOS `publicsearch.us` platform, whose robots rule disallows every
   path, so the registry classes them `robots_disallow` and 874,574
   instrument numbers (475,666 Dallas, 398,908 Collin) stay CAD-reported and
   unverified. What would unblock them is a route that platform permits —
   its own bulk or API terms, or the county's own portal if one exists
   beside it — not another attempt at the search page.
3. Every export format the tax-roll sweep imports has now been read where it
   carries a deed column: the Orion bundle's Sales table and Collin's
   parcel-layer DBF on 2026-09-18, and the GIS parcel layers on 2026-09-19.
   The certified-roll CSV, WCAD's open-data Property export, XLSX, SWDS and
   the PACS report/CSV carry no deed column, checked against each one's
   header — but WCAD's portal publishes the vendor's Sales table beside that
   export, and reading it on 2026-09-19 added Williamson ("Williamson's
   portal" above). The remaining four districts' own sites were read the same
   day and none of them is a deed source: Ector's SurfaceParcel.dbf (77,701
   features) carries the roll's account, legal description, owner and mailing
   address but no deed, volume, page, instrument or deed-date column; Garza
   and Grimes publish only roll files; Sabine's site links no downloads at
   all. All four are recorded under `surveyed_other_formats` in
   `data/deeds/sources.yaml`. **Closed, not pending:** the 66 certified-roll districts were
   surveyed on their own Data Records pages on 2026-09-19 and, apart from
   DeWitt's and Freestone's parcel shapefiles, publish no bulk
   real-property file with a deed reference in it ("The certified-roll
   districts, surveyed" above). The next lever for those 64 is the county
   clerk's index, not another district file.
4. The Harris film-code path: lookups by Film Code for the 1.35 M older
   references, once two-reference verification shows what the field answers.
5. Harris index enumeration by date range for parcels whose references the
   district never printed — after reading the clerk's terms for search volume.
6. Document images: Harris copies through the copy-order flow (a person's
   decision and purchase), Travis free watermarked copies through a person's
   browser; OCR with page evidence (`platform/bulk/ocr_mgmt_plans.py`'s
   tesseract path) is ready for either.
