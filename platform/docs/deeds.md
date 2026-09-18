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
| Property Data Export (Fort Bend) | 1 | Sales table: DeedDate, InstrumentNumber, Book, Page, PrevOwnerName, InstrumentType, DeedType | 918,380 references |
| True Automation web export (Hood, Midland) | 2 | `export_websale.txt`: websale_dt, websale_deeddate, deedvol, deedpage, grantor, instrument | keyed by websale_id = webprop_id |
| Orion bundle (Orange) | 1 | the Property Data Export beside the Orion export: the same Sales table Fort Bend posts | the bundle wraps each table in its own zip, so the Sales table is found by the columns it carries rather than by a path ("The Orion bundle" below) |
| DCAD's own export (Dallas) | 1 | ACCOUNT_INFO.CSV: DEED_TXFR_DATE, and the instrument number and deed date the district prints inside its legal lines | the host answers 200 to a range request, so the 198 MB zip is downloaded whole and its 337 MB member streamed out of it, never extracted ("Dallas" below) |
| certified-roll CSV (65), WCAD, DBF, XLSX, SWDS, PACS report/CSV | 70 | none read | the certified-roll CSV prints no deed column |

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
- 129 counties are `unresearched`: the county site was unreachable from here
  (43 URL errors, 9 HTTP errors, 4 with no site in the directory) or its
  pages showed no records-search link. The next action names the county site.

`deeds_clerk.py --requests` prepares a Public Information Act request for a
bulk index extract under `records_requests/deeds/` for every county whose
index cannot be retrieved from here by means the site permits (75 today).
Nothing is sent by code.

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
2. Dallas County's clerk search, to check whether the instrument numbers the
   district prints are its file numbers — 475,666 references are held
   unverified for want of that one reading ("Dallas" above).
3. The Collin DBF's deed columns, if present. (The Orion bundle's Sales table
   was read on 2026-09-18 — "The Orion bundle" above.)
4. The Harris film-code path: lookups by Film Code for the 1.35 M older
   references, once two-reference verification shows what the field answers.
5. Harris index enumeration by date range for parcels whose references the
   district never printed — after reading the clerk's terms for search volume.
6. Document images: Harris copies through the copy-order flow (a person's
   decision and purchase), Travis free watermarked copies through a person's
   browser; OCR with page evidence (`platform/bulk/ocr_mgmt_plans.py`'s
   tesseract path) is ready for either.
