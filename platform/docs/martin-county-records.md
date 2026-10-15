# Martin County: the clerk's records, as delivered, and how they load

Martin County's clerk sold Acre its complete back file (tracker: purchased, thumb drive,
"sovereignty through Aug 2026: all documents and indexes, plus district court minutes and
index and probate minutes and index"). The vendor is LGS. The drive's contents were put on
a OneDrive folder ("Texas GLO Project/data/raw", shared as a link) and that link is what
`platform/etl/lgs_drive.py` reads. Nothing is written back to the drive.

## What is on the drive (88.4 GB, 18 folders, read 2026-10-14)

| Folder | What it is | Size |
|---|---|---|
| Official Public Records | OPR Vol 1 to 1000+, one scanned PDF per volume (1993 to present) | 37.1 GB |
| Deed Records | DR Vol 1 to 330, one PDF per volume (to 1992) | 17.2 GB |
| Deed Trust | DT volumes as PDFs, plus a TIFF image set | 14.2 GB |
| Index Books | Direct and reverse index books 1883 to 1992, scanned (26 PDFs, plus TIFFs) | 7.8 GB |
| OGL Records | Oil and gas lease volumes 1 to 45 | 3.7 GB |
| District Court Minutes, Probate Minutes | 65 and 66 volumes | 6.1 GB |
| Field Notes, Plats Vol 1 to 5, ACL, liens, abstracts of judgement | Volumes as PDFs | 1.5 GB |
| OPR Index | The vendor's instrument return log (numeric) and grantor and grantee logs: one Word document a year to 2011, then one a month; 1993 to 1995 as scanned PDFs | 150 MB |
| Updated OPR Indexes | The clerk's yearly GRANTOR and GRANTEE INDEX as text PDFs, 1993 to 2022 | 60 MB |
| Probate Index, DCM Index | Excel workbooks | 5 MB |

The volumes are whole books, not one file per instrument: an instrument is reached by
volume and page. Everything from 1993 on is in the OPR volumes; the deed-record,
deed-of-trust and oil-and-gas-lease volumes are the earlier books.

## What loads today

**The index, 1993 to present.** `platform/etl/lgs_returnlog.py` parses the numeric return
logs (a fixed-width Courier report: number, type, volume and page, file date and time,
instrument date, legal description, then the grantor and grantee lines; Word documents to
2019, text PDFs from 2018, the column edges read from each print's own header) and, from 2020
on, the vendor's monthly INSTRUMENT# INDEX print (`platform/etl/lgs_grantorindex.py`, which
also reads the yearly GRANTOR INDEX PDFs that fill any number a log lacks). It writes
`cad_local/Martin.instruments.json`, the file the records desk reads; on 1996 the return log
and the yearly grantor index give the same 2,104 instruments.

    export ACRE_LGS_LINK='<the share link>'
    python3 platform/etl/lgs_drive.py --county Martin --get "OPR Index"
    python3 platform/etl/lgs_drive.py --county Martin --get "Updated OPR Indexes"
    python3 platform/etl/lgs_returnlog.py --county Martin --src "cad_local/raw/martin/OPR Index" \
        --grantor-index "cad_local/raw/martin/Updated OPR Indexes" --write

Each record keeps the legal description as printed and the survey unit parsed from it
(section, block with township, survey, abstract, lot, league and labor). Martin's land is
laid out in school-land leagues ("LGE 248 HARTLEY CSL") and T&P railroad blocks ("SEC 29
BLK 37 T-2-N T&P RR"); the survey layer carries a league as the section, and the parser
does the same, so the desk's matcher finds them. "SEE RECORD" (about a fifth of rows) means
the index carries no legal description: those rows reach a tract only through its parties,
and only when they name no other land.

On the desk, a tract's documents tab now lists its instruments with the match label
(EXACT, ABSTRACT, NAME ONLY), the type chips, the copy-request builder and the runsheet.
On the large ranches the name-only rows run to thousands (operators on every lease in the
county), so they start folded behind a toggle.

**Images by volume and page.** `instruments.pages_of` renders a clerk row's pages from a
held volume (`cad_local/raw/martin/volumes/<BOOK>/<vol>.pdf`, fetched by
`lgs_drive.py --volumes OPR --vol 60`), at 150 dpi into `cad_local/pages`, through the page
endpoint; the reader, the flags and the runsheet then work on the real instrument. A
per-volume page offset (`volumes/offsets.json`, `{"OPR/60": 2}`) covers scans that do not
start at book page 1. The page span of an instrument is taken from the next instrument's
first page in the same volume; the log carries no page count.

## What does not load yet, and what it takes

- **Volumes in this environment.** The session's data-handling guard blocks downloading the
  volume scans here (they carry people's names). The code path is written and unit-tested on
  a synthetic volume; running it needs the command allowed, or the volumes placed beside the
  portal by hand. 88 GB will not fit this container in any case; volumes are fetched on demand
  and cached.
- **1883 to 1992: the index books.** The index for those years exists only as 26 scanned,
  hand-written ledgers (direct by grantor and reverse by grantee, by period; the 1991-1992 book
  points into the OPR volumes and the mechanics-lien book, the earlier books into the deed
  records). Every page of every book is handwriting, so OCR reads nothing; each page is read by
  a vision model into rows. The readings live in the repository under
  `data/records/martin/index_books/<book>/<page>.json` (county, book, page, side, the record book
  the page points into, the rows as written with "?" on a word not read with confidence, and a
  note on the page), and `lgs_returnlog.py --index-books data/records/martin/index_books` loads
  them into the instruments file as rows keyed `IB-<book>-<page>-<line>`, with the book's own
  period supplying the century of the ledgers' two-digit years. `platform/etl/lgs_htr.py` is the
  automatic reader (one page per call, the ledger's column headings in the prompt, a resumable
  run); it needs an `ANTHROPIC_API_KEY` in the environment. Without one the pages are read in the
  session, page by page, which is how the first book was done.

  Done by hand in the session: **(1A) DIRECT (1991-1992)**, all 316 pages (7,759 rows, 7,694 into OPR
  volumes 1 to 24, 65 into the mechanics-lien book MML 10); **15 DIRECT (1988-1990)**, all 404 pages
  (11,518 rows into deed-record volumes 292 to 325 and MML 9 and 10); **14 DIRECT (1985-1987)** pages 1
  to 140; and one gold page (page 40 of 1 DIRECT-REVERSE 1883-1907, 43 rows). Rows the clerk struck
  "Error" are left out and noted on their page with where the entry was made again. The desk reads
  the ledgers' name order both ways ("Yater Willa Jo" and "Willa Jo Yater" are the same party).

  **The rest of the DIRECT books by the API (2026-10-15).** A pilot read the same 20 hand-read pages
  (744 rows) with three models and scored them against the hand readings with
  `platform/etl/lgs_htr_compare.py`:

  | Model | Right book and page | Book, page and both names | Missed / invented rows | $ a page |
  |---|---|---|---|---|
  | Sonnet 5.5 (effort low) | 91% | 74% | 1 / 1 | 0.05 |
  | Haiku 5.5 | 86% | 51% | 20 / 20 | 0.005 |
  | Haiku 4.5 | 6% | 0% | invents most rows (it sees the page at 1568 px) | 0.02 |

  On the 1883-1907 page Sonnet held 86% / 60%, Haiku 5.5 63% / 23%. The hand readings are not
  perfect either, so part of each gap is the reference's. Sonnet 5.5 through the Message Batches API
  (half price) reads the rest: `lgs_htr.py --batch` submits a book in batches of 64 pages, logged in
  `data/records/martin/index_book_batches.json` (in the repository, so any session can collect them),
  and `lgs_htr.py --collect` writes the finished pages. Done 2026-10-15: books 14 (pages 141 on), 13,
  12 (fetched again: 435 pages), 11, 10, 9, 8, 7, 6, 4&5, 2&3 and 1, 4,967 pages in 85 batches, 151,912
  rows, no page failed; 26.6 million input and 16.6 million output tokens, $109.52 at the batch price.
  Every DIRECT book is now read: 5,828 pages, 175,542 rows, 1883 to 1992.
  A spot check (book 14 page 144) has every book, page and date right; the errors left are mostly a
  cursive capital read as its neighbour ("Dill" for "Gill" on the G tab). The key sheets and tab
  dividers come back as pages with no rows, as in the hand-read books.

  **The eleven REVERSE books (1935-1992, by grantee), 2026-10-15.** The same batch run read 4,696 of their
  4,705 pages, 133,519 rows, for $97.40 at the batch price. Nine pages (6 REVERSE 91, 100, 143, 149,
  167, 173 and 337; 7 REVERSE 228 and 294) failed when the account's API credit ran out, and were then
  read by hand in the session (208 rows, every pointer checked against the DIRECT books; their notes
  say where the two disagree). Every REVERSE page is now read: 4,705 pages, 133,727 rows. The API work
  on the index books came to about $210 with the pilot.

  `lgs_returnlog.py` loads the DIRECT pages first, then each REVERSE line: a line pointing at the same
  record book, volume and page as an instrument a DIRECT page holds adds its names to that instrument
  (kept on it as `reverse_lines`, so the desk finds the instrument by either party as the grantee
  index wrote it); a line with no DIRECT match becomes an instrument of its own, marked "found only in
  the reverse index" (a DIRECT entry the reader or the clerk missed).
- **Probate and court indexes.** `platform/etl/lgs_courtindex.py` reads the clerk's probate index (the
  newest "PROBATE INDEX THRU" workbook: 1,945 causes, guardianships left out) and the district civil
  index (five workbooks: 4,527 land causes, by plaintiff-defendant pair) into `cad_local/Martin.probate.json`
  and `cad_local/Martin.court.json`. Only land suits are read (real property, title, trespass to try
  title, tax suits, condemnation, partition, declaratory judgments, liens, leases, easements, forcible
  detainer); divorces, custody, child support (Title IV-D), protective orders, injuries and debts are not.
  A cause reaches a tract when a name on it is a party in the tract's chain or the owner on the roll.
- **Property files.** `platform/etl/property_files.py --county Martin` gathers, for every tract in
  `cad_local/Martin.json`, everything recorded that runs with it: the instruments (1993 on) with their
  match label and why, the index-book rows before 1993, the probate causes and land suits, the surveys
  it lies in and the roll owner, into `cad_local/property_files/Martin/<apn>.json`. The desk serves a
  tract from its file (a couple of milliseconds) while the file was built from the current instrument,
  probate and court files, and matches live otherwise; rebuild after `Martin.instruments.json` is
  rebuilt. The match also ties records by the roll owner now, and reads index-book names as the ledgers
  write them (capacities, "et al" and notes in brackets set aside).
- **The index books' land descriptions.** From the 1930s to the mid-1980s the ledgers describe the land
  in their own shorthand: "Sec 26-35-3-N" or "NW1/4 11-37-1S" (section, block, township), "B-35",
  "Tsp 1-N", "Sect.", "Sec No.", a T&P section written "Sur 25", "Labor 22, League 260, Borden Co. Sch.
  Land", several sections at once ("Sec 40-42-44 Blk 35"). `ledger_legal` in `lgs_returnlog.py` rewrites
  that into the vendor index's terms; a description that names no land ("See Rec", a ditto mark,
  acreage alone, "See Vol. 54, Page 12") reads as "See Record" and the row can still reach a tract by a
  party in its chain; a REVERSE line supplies the description where the DIRECT line wrote "See
  Record". The matcher, `MATCH_VERSION` pf-3, holds a row's township to the survey's (Block 35 T1N is
  not 35 T2N, and block 4 is not block 41, which the old prefix test let through), takes any of several
  sections named in one block, reads a section, block and township with no survey named as the T&P
  grid (the vendor's index writes "SEC 30 BLK 37 T-2-N" that way too), ties a row that names the
  tract's section with no survey or block by a party in its chain (NAME ONLY), and gives a row naming
  a survey laid out in blocks but no section an ABSTRACT link only where it names the tract's block
  (540 rows naming "T&P" alone had reached up to 319 tracts each).
- **The instrument text itself.** Every volume page can be read the same way: tesseract for
  typed pages (free, slow: on the order of days of CPU for the whole county), a vision model
  for handwritten pages (paid per page). The reader already pulls terms and flags from page
  images; the transcription is what feeds it.
- **Durability.** `cad_local` is not in git and this container is reclaimed when idle. The
  instruments file rebuilds from the drive in minutes; rendered pages and transcriptions need a
  home of their own (a bucket, or the machine the portal runs on).

## Counts (build of 2026-10-15, after the DIRECT and REVERSE index books)

| | |
|---|---|
| Instruments in `Martin.instruments.json` | 316,486: 134,676 with file numbers 1993 through August 2026, plus 181,810 from the index books 1883–1992: 174,904 from the DIRECT pages (all 5,828) and 6,906 found only in a REVERSE book (all 4,705 pages); 127,459 REVERSE lines added their names to the DIRECT instrument they point at |
| From the numeric return logs (Word, 1993 to 2019) | 1993 to 1995 and 1996 to 2019, one document a year to 2011 and one a month after |
| From the numeric index PDFs (the vendor's web print, 2020 to 2026) | 2020 to August 2026, one a month |
| Added from the yearly grantor index PDFs | 1,158, almost all in 2017, where the monthly logs miss two months |
| Legal description parsed to a survey unit | 140,428: 90,925 of the 1993-on rows (68%) and 49,503 of the index-book rows (27%; the ledgers describe the land from the 1930s to the mid-1980s and write "See Record" after) |
| "SEE RECORD" or another entry that names no land | 14,135 "SEE RECORD" in the vendor's index, plus "SEE INSTRUMENT", "MULTIPLE PROPERTIES" and references; 129,107 index-book rows (See Rec, ditto marks, acreage alone, references) |
| Property files (`cad_local/property_files/Martin`, match pf-3) | 459 tracts, 463 MB: 667,933 instrument links (120,917 EXACT on 441 tracts, 9,273 ABSTRACT, 537,743 NAME ONLY); 350,651 of them index-book rows on 404 tracts (32,050 EXACT, 4,043 ABSTRACT, 314,558 NAME ONLY; 38,509 found only in a REVERSE book); 257 probate causes on 157 tracts, 4,601 land suits on 392 tracts; 14 tracts with no instrument. Before the land descriptions were read (pf-2): 498,172 links, 48,903 EXACT, 12,617 ABSTRACT. The NAME ONLY and court counts grew with the chains: more EXACT conveyances put more past owners in each tract's chain. A tract's page is served from its file in under 100 ms |
| Duplicate file numbers across overlapping monthly prints | 9,495, the later print kept |
| Without a party | 18 |

Per year (index rows): 1993–95 9,125 · 1996 2,101 · 1997 2,149 · 1998 1,951 · 1999 1,604 · 2000 1,777 · 2001 1,585 ·
2002 1,777 · 2003 2,081 · 2004 2,212 · 2005 2,214 · 2006 2,711 · 2007 3,883 · 2008 4,314 · 2009 3,654 · 2010 4,607 ·
2011 4,275 · 2012 7,282 · 2013 7,645 · 2014 4,820 · 2015 5,092 · 2016 5,568 · 2017 5,376 (+1,141) · 2018 7,030 ·
2019 7,283 · 2020 5,684 · 2021 5,989 · 2022 7,164 · 2023 6,435 · 2024 6,756 · 2025 5,713 · 2026 3,156 (to August).

On the forty largest tracts in the index (4,518 acres down), every one finds instruments: 12,215 EXACT,
1,853 ABSTRACT and 168,902 NAME ONLY rows in all; a documents call takes about a second once the
county's file is cached in the portal (the first call after a restart reads the 70 MB file, three seconds).
The 1996 yearly grantor index and the 1996 return log agree to the instrument (2,104 each), which is
the check that both parsers read the reports right.
