# Land records and deeds: what the county clerks hold, and how Acre AI reads it

Texas is a non-disclosure state: no sale price is public, and title, easements, liens, mineral severances and probate
live in each county clerk's recording office. This guide covers the deed-records program end to end: the references
the appraisal districts already publish, the 254 clerk offices, the bulk-records campaign, what happens when a county's
drive arrives, the delivered-archive pipeline (built on Martin County), and the portal's land records desk. Sources:
`platform/docs/deeds.md`, `deeds-coverage.md` (generated 2026-09-21), `deeds-registry.md` (generated),
`deed-drive-day-one.md`, `deed-ocr-plan.md`, `martin-archive.md`, `martin-audit.md`, `martin-county-records.md`,
`docs/land-records-desk-2026-10-08.md`, `records_requests/deeds/`, and the code in `platform/etl/{deeds_*,lgs_*,
clerk_contacts}.py`, `platform/deeds/`, `platform/portal/{landrecords,instruments,dossier,docarchive,recordstatus,
records_sample}.py`.

## Three kinds of record, kept apart

1. **A CAD-reported deed reference** — what the appraisal district typed beside the account (an instrument number, a
   film code or a volume/page, and a date the district calls its sale, deed or recorded date). `deeds_refs.py` gathers
   them into `cad_local/<County>.deeds.json` with every raw value preserved, labelled **CAD-reported, unchecked against
   the clerk**.
2. **A clerk index row** — the clerk's own index entry (file number, file date, instrument type, volume/page,
   grantors, grantees, legal fields, page count). `deeds_clerk.py --acquire` retrieves them from a search the clerk
   publishes for that purpose (Harris today) into `cad_local/<County>.instruments.json`.
3. **A recorded ownership event** — what a clerk row supports once matched to a parcel (`deeds_history.py`), classified
   by the clerk's own instrument types (`data/deeds/instrument_types.yaml`). **Only a conveyance-class instrument is a
   transfer**; a deed of trust, lien, release, assignment, easement, lease, affidavit or probate filing never moves title.

`deeds_bulk.py` stamps the parcel (`parcel.deed_refs`, `deed_ref_latest`, `deed_transfers`, `deed_history_note`, …)
and `sitelines.deeds_line` renders it, ending with the sentence that it is **not a title opinion or a statement of
current ownership**.

### Matching rules
- A clerk row is matched to a parcel **only** by the county-scoped instrument identifier the district printed and the
  clerk indexed. **Never by a name, an address or an acreage.**
- The clerk's legal-description fields are compared with the district's legal text: corroborated, disagrees (kept, the
  event not counted), or nothing to compare. Conflicts stay on the record.
- Partial interests, mineral reservations, water-right conveyances, easements and leases are recorded only from a
  **read document** with its page reference.
- Nothing claims complete title, clear title or verified current ownership.

### Coverage (2026-09-21)
234 of 254 counties researched in the clerk registry; CAD deed references ingested in **64 counties** — 5,423,566
parcels (84.7% of those counties' parcels; 7,935,713 references); 300 clerk index rows retrieved (Harris), 365 parcels
linked, **0 document images read**. Registry access classes: vendor_unverified 99, robots_disallow 86 (e.g. GovOS
`publicsearch.us`, which disallows every path — so 874,574 Dallas and Collin instrument numbers stay unverified),
no_online_index 32, unresearched 20, vendor_login 15, public_index_search 1, browser_challenge 1. Per county:
`30-county-status-matrix.md` (refs and years) and `ref-deeds-coverage.md`.

## The 254 clerk offices (`deeds_clerk.py`, `clerk_contacts.py`, `data/deeds/`)

`deeds_clerk.py` (1,561 lines) is the registry of every county clerk's recording office: where its real-property
index and images are, how they can be reached (the access class), what the vendor's terms and robots rules permit, the
county's own official site. `clerk_contacts.py` builds the mailing list for the recording offices from what each county
publishes. Stores: `data/deeds/clerks.yaml`, `clerks_verified.yaml`, `official_sites.json`, `county_sites.json`,
`publicsearch_hosts.json`, `vendor_robots.json`, `oca_county_clerks_2025.json`, `discovery*.json`, `sources.yaml`,
`coverage.json`. Generated view: `ref-deeds-registry.md`.

## The bulk-records campaign (records_requests/deeds/)

The fastest legitimate route to clerk records at scale is to **ask each clerk for a bulk copy** of its real-property
index and images (the "backfile") and the price of updates. Requests went out by email in late September 2026
(`clerk_emails_sent_2026-09-25.csv`, resends `2026-09-27`, phone follow-ups in `call_log_*.csv`), and the replies are
tracked in **`clerk_replies_tracker.csv`** (county, status, what they offer, backfile price, updates, next step).
Supporting files: `Texas_County_Bulk_Records_2026-09-30.xlsx`, the price sheets for responding counties (2026-10-01 to
2026-10-17), the no-reply call list, `drive_needs_2026-10-01.csv`, signed or filed forms under `forms/`, and one
`<county>_recording_index_request.txt` per county.

**We are in the quoting phase.** Read `ref-clerk-email-rules.md` (core) before any email: counties that have quoted get
no more emails; never re-ask what a clerk answered or resend to anyone who replied; a follow-up to a county that
acknowledged is a short check-in; use the contact, form, portal or vendor the county named; everything is a draft until
Ethan says to send; no orders, charges or payments without Ethan's say-so; record every draft, send and reply in the
tracker; when unsure, ask Ethan.

Where it stands (tracker last changed 2026-10-17): of 254 counties, **157 quoted**, 19 quote pending, 11 acknowledged,
13 replied with a question or form open, 47 with no reply recorded, 5 offering no bulk copy, **1 ordered** (Bexar,
free bulk copy, drive to send) and **1 purchased** (Martin). 154 counties carry a numeric backfile quote (median about
$590). The county-by-county answers and quotes are in `31-clerk-records-campaign.md`; the stage reading is
`platform/portal/recordstatus.py`'s (`requested → replied → quoted → ordered or purchased → delivered → indexed → page
images held → machine-read → linked to tracts → checked by a person`, never inferring between stages).

## When a county's drive arrives (`platform/deeds/`)

1. **Inspect, read-only** (`inspect_drive.py`, `Inspect-County-Drive.bat` on Windows — `ref-deed-drive-day-one.md`):
   a plain-words report of images and pages by decade, the index files and their columns, any viewer program, damaged or
   empty files, and a small sample pack.
2. **Import** (`import_drive.py`): copy the delivery into the deed-records store, one county per directory, originals
   preserved.
3. **Index format** (`index_format.py`): one deed-index format for every county, with readers for each clerk's export.
4. Then the delivered-archive pipeline below (page reading, instruments, reconciliation, links).

## The delivered-archive pipeline (built on Martin County)

Martin County's clerk records were purchased from its vendor (LGS) and delivered through a shared drive whose link
lives only in the `ACRE_LGS_LINK` environment variable (never stored). The page pipeline reads it with **local tools**
(tesseract, poppler; the share is read, never written), with evidence kept for every value:

| Step | Module | Does |
|---|---|---|
| Manifest | `lgs_manifest.py` | every file at any depth with its drive checksum and a stable source id; PDF pages counted by byte range; exact duplicates linked, not deleted |
| Pages | `lgs_ocr.py` | every page through a recorded route: native scan image, pixel hash (repeats recorded as duplicates), ink (blank only by its image), tesseract 5 with line boxes and confidence, rotation retry; resumable page by page, a failed page retried three times then kept as failed |
| Index anchors / both ways | `lgs_reconcile.py` | the county's indexes (return logs 1993 on, index books before) located in each volume and confirmed by a named party; every index entry located or explained, every instrument without an entry listed |
| Instruments | `lgs_extract.py` | volumes divided into instruments at the index's pages; what each states extracted, every value tied to its page and lines |
| Links | `lgs_links.py` | citations between instruments, instruments to tracts, a review queue — each link with its evidence and a status |
| Courts and volumes | `lgs_causes.py`, `lgs_volumes.py`, `lgs_courtindex.py`, `lgs_grantorindex.py`, `lgs_returnlog.py` | probate and civil causes; which volumes are present, missing or duplicated |
| Handwritten index books | `lgs_htr.py` | the county's handwritten and typed index-book pages read by a vision model into index rows (submitted in batches, resumable, usage logged per page) — run in October 2026 under the authorization in force then |
| Checks | `lgs_verify.py`, `lgs_htr_compare.py` | machine reading against a reference reading of the same page (hand readings included), kept apart by who made the reference |
| Portal | `docarchive.py`, `dossier.py` | the archive searchable (documents, pages, coverage, review queue, tract timelines); one property's research register |

`platform/etl/lgs_cycle.sh Martin <hours> <workers>` runs one cycle and commits; nothing runs between cycles (there is
no hosted worker). Status (`data/records/martin/`, Oct 21–25): the manifest lists the delivery by series (e.g. Deed
Records 330 files / 231,941 pages; Deed of Trust 32,573 files); 347,085 index entries with 46,421 confirmed in a volume;
47,143 documents linked so far, with tract links classed corroborated (28,495), candidate, same-survey-only, names-only
(62,603) and conflict (1,424) — "a tract link is a lead with its evidence, not a title finding".

**The Martin work is paused**: no further Martin processing (OCR, extraction, linking) until Ethan says otherwise. Its
outputs are an example of the method only, and Martin documents never support Hill Country tracts.

## The land records desk (portal)

`landrecords.py`, `instruments.py`, `waterdesk.py`, `records_sample.py` (`ref-land-records-desk-2026-10-08.md`):
find the abstract, search the records, open the matched tract, then its documents, a machine reading of each, the
analysis, the pay zones and wells, and the runsheet. **Live**: original surveys and abstracts (311,195 surveys
statewide, RRC/GLO), parcels inside a survey (StratMap), wells on and around a tract (1,397,367 statewide), each well's
W-1 permit detail (cached, one well at a time with a pause). **Instruments**: clerk index rows where a county is loaded.
**Sample**: `records_sample.py` — 14 fictitious instruments (parties named Sample, Example, Demo…) watermarked and labelled
in four places, shown only on request and only where no clerk rows are loaded. Instrument-to-tract match labels: EXACT
(abstract or survey **and** section and block), and weaker labels below it — the matching rules above apply.

## Standing rules for records work

- Names alone are never enough for a confirmed parcel or person match.
- A machine-generated history is never labelled a certified title opinion.
- Model confidence or agreement between two readers is not independent verification.
- Preserve original files unchanged; never delete user data to make room.
- No purchases, paid OCR/LLM APIs, uploads of the archive to a new service, or contact with anyone without Ethan's
  authorization; no claim that background processing continues unless a real process is running.
- Private party names on scanned documents are covered in anything shown outside the workspace (films, demos).
