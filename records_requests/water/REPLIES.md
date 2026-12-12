# Replies to the 34 water records requests: from Gmail to the stores (round 7, step 65)

The 34 requests went on 2026-10-31: the oil set's nine (`oil_set_reply_log.csv`), TCEQ's reclaimed-water request
(`tceq_reclaimed_request_log.csv`) and the other 24 (`frac24_reply_log.csv`). Every reply is due 2026-11-17. The daily
check-in looks for replies; whoever handles one follows this page, after reading `records_requests/deeds/EMAIL_RULES.md`.

## 1. Save and log it

- **The records stay in Gmail.** While a reply is worked on, its attachments are saved under
  `records_requests/water/replies/<log>_<n>/` (for instance `replies/frac24_13/`). That folder is git-ignored: no record
  a district sends enters git, only the stores built from it.
- **A reply that comes as a Google Drive link goes to Ethan to download.** Nothing here fetches from Drive. Once he has
  saved the files, they are logged like any attachment.
- **Log it:** `python3 records_requests/water/log_reply.py --log frac24 --n 13 --received 2026-11-12 --kind estimate
  --fee 45.00 --note "itemized estimate" replies/frac24_13/*`. It writes the reply's date, kind and fee into the
  request's own log, and each attachment's name, size and sha256 into `reply_attachments.csv`.
- **The kinds:** `records`, `partial`, `estimate`, `clarification`, `no_records`, `ag_ruling` (the office has asked the
  Attorney General for a ruling), and `acknowledged` (the office confirmed receipt and nothing more). A second reply to
  one request is added after the first, never over it.
- **An acknowledgement is not an answer.** It is noted with its date, but `reply_received` stays empty until records, an
  estimate, a question, a no-records answer or a ruling request comes, so a request only acknowledged by its due date
  still gets its follow-up.
- **No person's name or personal address is stored.** A note names the office ("the District's office"), not whoever
  signed. A note or an attachment name holding an e-mail address is refused until reworded or renamed. An attachment
  whose file name names a person, as an invoice made out to the requester does, goes in with `--name-not-kept FILE`
  instead of among the files: it is logged by its size and sha256, and its row says the name is not kept.
- **Nor is the requester's own address.** A send is recorded as from Ethan's Gmail, and a text kept under `sent/`
  reads `[his Gmail address: not kept in the repository]` where his address stood. The ETL suite fails on the
  address in any tracked text outside `data/` and the deed records.

## 2. What a reply needs back

Every answer goes in a Gmail draft in the office's own thread. The check-in never sends: Ethan sends the draft, or tells
a session he's in to send it.

| The reply | The draft | For Ethan |
|---|---|---|
| A quoted charge or itemized estimate | The same day, an acceptance: he accepts the estimated charges, and asks them to send the records with the invoice or payment instructions. It repeats nothing of the request. | The amount, and the date the acceptance is due: ten business days after the estimate, or the request is withdrawn (§ 552.2615) |
| An invoice, a deposit request or payment instructions | none | The amount, how to pay and the date it's due. Paying is his. TCEQ asks a 50% deposit on an estimate of $100 or more. Never enter card or bank details anywhere |
| A clarification, a narrowing, a form or a portal | The answer, for him to review | What they asked |
| A bounce | none: find the office's other published address first | Where the second address came from, before anything goes to it |
| Nothing by its due date (from 2026-11-18) | A short follow-up in the request's own thread, asking when the records or an estimate can be expected. It repeats nothing of the request | Which offices are past due |

Never resend a request to anyone who has replied.

## 3. Ingest the records

| What came | Where it goes | How |
|---|---|---|
| A district's rules, or its answer on a frac-supply well | The district's `oilfield:` block in `data/water/district_rules.yaml` | Read by hand. A rule text a district sends is read into the block's question values with the record it rests on, as the blocks were read in round 2. An answer that is not rule text goes in the block's `responses:` list, apart from the rule values: `received`, `kind`, `record` (the attachment's sha256 from `reply_attachments.csv`, or "Gmail message <id>" where the reply's own text is the answer) and `says`, the office's own words. The clause quotes it, dated, after the rules (since 2026-11-02, Lost Pines GCD's); it never changes a rule value. |
| A permit register | `data/water/district_permit_registers/<slug>.json` | `python3 platform/bulk/import_district_permit_register.py --district "<name>" --file replies/<log>_<n>/<file> --received YYYY-MM-DD --request-ref <log> n=<n>` keeps counts, sums and a size distribution by use, county and aquifer. A list kept in several sheets under the same columns is read as one with `--sheet` given once a sheet (since 2026-12-12). No holder name, permit number or per-permit volume is carried. |
| Reported production | The same importer's production figures; `data/water/district_reply_production.yaml` where the office sends a printed report; or `district_production.json` where the district's report is a published one | A district that keeps its permit totals and production in one workbook a year (Lost Pines GCD's producer sheets): `python3 platform/bulk/import_district_permit_register.py --district "<name>" --received YYYY-MM-DD --request-ref "<log> n=<n>" --producer-sheets replies/<log>_<n>/<files>`. Each year enters as the sheet's printed totals beside the same sums over every producer row; no label, and no sum over fewer than three producers, is carried. A printed report (a PDF or a scan) is read by a person into `data/water/district_reply_production.yaml`, every page rendered and read by eye beside its text layer (Medina County GCD's usage report, since 2026-11-14): the figures it prints for the District and each aquifer, as printed, with their pages, each a sum over three permits or more in the District's register, and no column that beside the register could give one permit's volume back. `replyproduction.py` puts them on the groundwater line. A district's own readings, a row for each well and date (Hemphill County UWCD's meter readings, since 2026-11-14), go through `python3 platform/bulk/import_district_production_readings.py --district "<name>" --received YYYY-MM-DD --request-ref "<log> n=<n>" --file replies/<log>_<n>/<id>/<file> --entity-col COL --date-col COL --date-is reported|measured --volume-col COL --unit af|gal --unit-from "<how the unit is known>"` into `data/water/district_reply_production/<slug>_readings.json`: yearly sums, a year stated only where three wells or more read above zero, part years marked, and only the three columns named read. Since 2026-12-12 the same importer reads three more layouts: a permit's figure a year in a workbook a year (Lone Star GCD's: several `--file`s, `--entity permit`, `--date-is year`), a column a year (Southwestern Travis County GCD's: `--year-col COLUMN=YEAR`, `--part-year YEAR=WHY`), and a year split by use and by county where the rows carry them (Prairielands GCD's: `--class-col use=COL`, `--class-col county=COL`), each group under the same floor and no sum stated that gives one well's or permit's figure back. A summary sheet a district typed itself, a few cells and not a row for each permit or reading (Colorado County GCD's and San Patricio County GCD's, since 2026-11-15), is read cell by cell into `district_reply_production.yaml` as a printed report is, its formulas beside its values, and a figure the sheet counts no permits under is not kept. A yearly report with a page for each holder is read for its own district-total sentences alone (Plum Creek CD's reports for 2011 to 2025, since 2026-11-15), and no holder's figure is kept. A chart a district made is read bar by bar, as it prints them, beside its image (Central Texas GCD's 2025 chart by aquifer, since 2026-11-15): no total is made where it prints none, and a bar fewer than three permits made, counted on the District's own chart by permit where one is sent, is held back. A district's billing sheets are read for the foot total of their acre-feet column alone (Jeff Davis County UWCD's for 2021 to 2025, since 2026-11-15), with a count of the owners it adds, and no row. |
| Anything the request did not ask for, or a copy of what is already held | Nowhere yet | Logged with the reply and kept in `replies/`; the doc records what it holds, and a plan round decides whether it becomes a store |
| TCEQ's Chapter 210 authorizations | `data/water/reclaimed_auth.json` | `python3 platform/bulk/import_reclaimed_auth.py --file replies/tceq_1/<file> --received YYYY-MM-DD --request-ref tceq n=1` |
| TCEQ's volume reports (30 TAC 210.36) or the Chapter 321 Subchapter P production facilities | A new store, built when they come | It gets its `gaps.yaml`, freshness, site-fields and data-rights entries, with golden checks where it reaches a parcel row |

## 4. Follow through

- **Re-read** any golden row a reply moves (`python3 platform/etl/goldenparcels.py --check`, then the row's reader in
  `platform/qa/README.md`).
- **Update** `gaps.yaml` where an answer replaces an unknown.
- **Record** each reply in step 55's section of `platform/docs/oilfield-water.md`, and tell Ethan what arrived and
  whether anything needs him.
- **Run** `sh platform/checks.sh`, then commit and push.
