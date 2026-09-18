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
| PACS fixed width (49 counties, Travis among them) | 49 | deed_book_id, deed_book_page, deed_dt (MMDDYYYY), deed_num, legal_desc | sampled on Kenedy: 36% of the first 397 records carry a deed reference |
| Property Data Export (Fort Bend) | 1 | Sales table: DeedDate, InstrumentNumber, Book, Page, PrevOwnerName, InstrumentType, DeedType | 918,380 references |
| True Automation web export (Hood, Midland) | 2 | `export_websale.txt`: websale_dt, websale_deeddate, deedvol, deedpage, grantor, instrument | keyed by websale_id = webprop_id |
| certified-roll CSV (65), DCAD, WCAD, DBF, XLSX, Orion, SWDS, PACS report/CSV | 72 | none read | the certified-roll CSV prints no deed column; DCAD's ACCOUNT_INFO.CSV (deed transfer date) needs a whole download (its host answers no range request); Orion's Sales table is not yet read |

Party names the district printed on a sale row (grantor, grantee, previous
owner) are kept under private keys in the gitignored `cad_local` files and
never rendered; they are held apart from the CAD owner and from the parties a
clerk's row names.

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
| clerk registry, evidence, verified facts, instrument-type classes, coverage counts | `data/deeds/` | yes |
| prepared records requests | `records_requests/deeds/` | yes |

## Next feasible sources

1. Eleven PACS fixed-width counties whose export is another layout version
   (Bee, Caldwell, Delta, Galveston, Hudspeth, Kimble, Mitchell, Shackelford,
   Titus, Victoria, Wilson — recorded as `no_rows_read`: no record matched
   the 8.0.33 record length of 9,659; Bee's records are 9,248 characters, so
   no field position was guessed) need their
   district's own layout document beside the file; Yoakum likewise. Gregg's
   export download fails and Galveston's 2025 URL answers 404: re-discover.
2. DCAD's `ACCOUNT_INFO.CSV` deed-transfer date (Dallas, 693,556 accounts):
   a whole download, then the same extractor.
3. The Orion bundle's Sales table (Orange) and the Collin DBF's deed columns,
   if present.
4. The Harris film-code path: lookups by Film Code for the 1.35 M older
   references, once two-reference verification shows what the field answers.
5. Harris index enumeration by date range for parcels whose references the
   district never printed — after reading the clerk's terms for search volume.
6. Document images: Harris copies through the copy-order flow (a person's
   decision and purchase), Travis free watermarked copies through a person's
   browser; OCR with page evidence (`platform/bulk/ocr_mgmt_plans.py`'s
   tesseract path) is ready for either.
