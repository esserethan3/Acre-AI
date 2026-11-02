# Martin County: the earlier work, checked against the delivery

The figures given before the page-by-page run (18 folders, about 88 GB, five index folders "read",
10,533 index pages, about 316,000 listings, 1,945 estates, 4,527 land lawsuits) were estimates from the
work done on the indexes. Here each is checked against the manifest of every delivered file
(`data/records/martin/manifest/files.jsonl`) and the delivered files themselves. Checked 2026-10-15.

## The estimates

| Claim | Checked | How |
|---|---|---|
| 18 folders | **18** top-level folders | the manifest's paths |
| about 88 GB | **88.42 GB in 52,155 files**; 2 files are exact copies of another (same size and drive checksum), linked not deleted | the drive's own sizes and quickXorHash |
| 5 index folders read | **OPR Index, Updated OPR Indexes, Index Books, Probate Index, DCM Index** read; a sixth index, **Probate Minutes / OLD PRB MINUTES INDEX** (21 workbooks, 2011–2015), had not been, and now is (below) | each folder's files against the loaders' inputs |
| 10,533 index pages | **10,533 page readings in 25 books, equal book by book to the 10,533 page images** in `Index Books/INDEX BOOKS (TiFF IMAGES)` (e.g. 1 DIRECT-REVERSE 229 = 229, 13 REVERSE 512 = 512, (1A) REVERSE 299 = 299) | `data/records/martin/index_books/<book>/*.json` against the TIFF folders. The 26 PDFs in the same folder (25 books and a `BINDER.pdf`) are counted when the page run reaches them; until then their page counts are not claimed equal |
| about 316,000 listings | **316,486** instruments in `cad_local/Martin.instruments.json` (134,676 with file numbers from 1993; 181,810 from the index books) | the file |
| 1,945 estates | the desk's file has **1,945** probate causes from the newest workbook (guardianships and unnamed rows left out). Every workbook together, keyed by cause and name: **1,933 estates and 291 guardianships** | `lgs_courtindex.py` (desk) and `lgs_causes.py` (all workbooks). The difference: the desk counts rows, `lgs_causes.py` counts a cause once per person |
| 4,527 land lawsuits | the desk's file has **4,527** land suits; reading all five workbooks with family matters set apart first gives **4,524** land suits — three suits whose type also names a family matter are now counted as sensitive | `lgs_courtindex.py`, `lgs_causes.py` |
| index books "read in full" | **true**: every page image of all 25 books has a reading (DIRECT 174,904 rows, REVERSE 134,365 rows). The readings are model readings (an API run and the session), checked against hand readings on a 20-page pilot (91% of rows right to book and page); they are not each verified by a person | as above |

## What had not been used, and is now

- **Two 2017 months (March, June).** Their "NUMERIC" documents are a different report, the vendor's
  VOL/PAGE INDEX, so the return-log parser skipped them and the yearly grantor index filled the months.
  Read now and checked against that fill: the same 1,141 instruments, on the same volume and page every
  one. The report has fuller party names ("HARVARD, H LEE GP" where the grantor index has "HARVARD": 708
  grantor lists and 21 grantee lists are fuller) and lets each instrument's page span be counted (1,117).
  Its description, type or instrument date differs on 12 (171547's description loses its section number;
  171546's is fuller): there the grantor index's value is kept and the report's is kept beside it
  (`vol_page_index_differs`) for a person to settle from the page. `lgs_returnlog.py` merges it so from now on.
- **The older probate minutes index** (21 workbooks, 2011–2015): every cause in it is also in the probate
  index workbooks. It and all 23 probate index snapshots and the five district civil workbooks are now
  read whole by `lgs_causes.py`: 14,854 causes (4,524 land suits, 3,950 other civil suits, 4,156 family or
  personal matters, 1,933 estates, 291 guardianships). Family and personal matters keep their cause,
  type, dates and minutes reference only, never parties, and are never tied to land.
- **The minutes references** ("37-661,692;38-76") are parsed into 30,609 volume-and-page entries, with two
  spreadsheet faults repaired and said so (254 cells Excel had turned into dates, 611 with pages typed
  without commas); 59 are left as written. They are reconciled against the probate and district court
  minutes volumes as those are read.
- **The GRANTOR and GRANTEE logs** in OPR Index (369 documents, 1993 to 2026) list the same instruments as
  the numeric logs, sorted by party. Every six-digit instrument number in them (224,238 mentions) was looked
  up in the instruments file: all are there but seven, and none of the seven is a missing instrument: three
  are post-office boxes in return addresses (145595, 115220, 108827), one an IRA account number in a party's
  name (119205), and three are numbers the clerk marked WITHDRAWN (980750 in 1998, 104488 in 2010, 111929 in
  2011). The party logs add no instrument the numeric logs lack.

## A series that was unfamiliar: ACL

Identified from its own pages, not its name. ACL Vol 2, page 3 (1973) is a release of a materialman's
lien that cites "Volume 1 at page 427 of the Affid. Claiming Lien Records of Martin County, Texas"; ACL
Vol 12, page 400 (2000) is an oilfield supply invoice attached as an exhibit. **ACL is the Affidavit
Claiming Lien Records**: materialman's and mechanic's lien affidavits, eleven volumes (2 to 12; volume 1
was not delivered), 15,128 pages counted, delivered twice (11 PDFs of 2016 and 11 TIFFs of 2010, the same
page counts). The index books send lien entries to "MML" or "MM" volumes 3 to 10 (1956–1992), while the
Mechanics Lein folder holds only MML 4 and 7 to 11; so a lien entry is looked for in both the MML and the
ACL volumes, and a party named in the index found on the page decides which.

## Copies delivered twice

The per-page TIFF folders (Deed Trust: 32,367 pages; Index Books: 10,533; Probate Minutes: 4,315; Field
Notes: 2,132) and the ACL TIFFs sit beside PDFs of the same books. They are read after every PDF of their
series, and a TIFF page whose pixels equal a PDF page already read is recorded as its duplicate, so each
pair is verified by pixel hash as it is read rather than assumed.

## Volumes delivered, series by series

`lgs_volumes.py` (`data/records/martin/manifest/volumes.json`) lists each series' volume numbers, the gaps in
the run, the volumes delivered twice, and the years each volume covers, kept apart by how that is known:
inferred from the filing dates of the index entries pointing into it, or read from the instruments in it.

| Series | Volumes delivered | Gaps in the run | Delivered twice | Cited by the index (3+ entries) but not delivered |
|---|---|---|---|---|
| OPR | 1–1123 | none | — | — |
| DR | 330 files, volumes 1–325 | none | — | — |
| DT | 1–132 | none | 128 (PDF and a folder of page images) | — |
| OGL | 1–45 | none | — | — |
| MML (mechanic's liens) | 4, 7–11 | 5, 6 (and 1–3 before the run) | — | 16, 17, 18, 29, 174, 292 (index-book readings; some may be misread volume numbers) |
| ACL (affidavits claiming lien) | 2–12 | 1 (before the run) | 11 (PDF and TIFF) | — |
| DCM (district court minutes) | 1–65 | none | — | — |
| PM (probate minutes) | 1–47 | none | 34 | 145, 568 (likely misread) |
| PLAT, FN, AJ, FTL, STL | 1–5, 1–5, 4–5, 3–4, 2 | none | PLAT 3 | — |

Index entries whose volume the ledger reading left unclear ("?", "M&ML 10") are counted per series in the
file, not placed.
