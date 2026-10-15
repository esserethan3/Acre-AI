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

  Done: **(1A) DIRECT (1991-1992)**, all 316 pages (two printed key-table sheets, eight blank
  sheets and one tab divider carry no rows): 7,759 rows, 7,694 into OPR volumes 1 to 24, 65 into
  the mechanics-lien book MML 10. **15 DIRECT (1988-1990)**, all 404 pages (two key sheets, a
  divider and its key sheets carry no rows): 11,518 rows into deed-record volumes 292 to 325 and
  the mechanics-lien books MML 9 and 10; rows the clerk struck "Error" are left out and noted on
  their page with where the entry was made again. **14 DIRECT (1985-1987)** is under way. Plus one gold page (page 40 of 1 DIRECT-REVERSE 1883-1907,
  43 rows) read as the check sample. The desk reads the ledgers' name order both ways ("Yater
  Willa Jo" and "Willa Jo Yater" are the same party), so an index-book row reaches a tract
  through its parties like any other "SEE RECORD" row.

  To do, newest first: the rest of the DIRECT books 1883-1987 (14, 13, 12, 11, 10, 9, 8, 7, 6,
  4&5, 2&3, 1: about 5,100 pages, downloaded to `cad_local/raw/martin/Index Books/`; book 12's
  download is short of its listed size and is fetched again before it is read), then the REVERSE
  books (the same instruments by grantee: a cross-check, not new instruments). At the rate of the
  first two books (about 25 to 28 rows a page) that is roughly 130,000 rows.
- **The instrument text itself.** Every volume page can be read the same way: tesseract for
  typed pages (free, slow: on the order of days of CPU for the whole county), a vision model
  for handwritten pages (paid per page). The reader already pulls terms and flags from page
  images; the transcription is what feeds it.
- **Durability.** `cad_local` is not in git and this container is reclaimed when idle. The
  instruments file rebuilds from the drive in minutes; rendered pages and transcriptions need a
  home of their own (a bucket, or the machine the portal runs on).

## Counts (build of 2026-10-15)

| | |
|---|---|
| Instruments in `Martin.instruments.json` | 154,035: 134,676 with file numbers 1993 through August 2026, plus 19,359 index-book rows 1985–1992 (the (1A) and 15 DIRECT books, the first page of book 14, and the gold page) |
| From the numeric return logs (Word, 1993 to 2019) | 1993 to 1995 and 1996 to 2019, one document a year to 2011 and one a month after |
| From the numeric index PDFs (the vendor's web print, 2020 to 2026) | 2020 to August 2026, one a month |
| Added from the yearly grantor index PDFs | 1,158, almost all in 2017, where the monthly logs miss two months |
| Legal description parsed to a survey unit | 90,924 (59%; the index books carry no legal description, every row of theirs is "See Record") |
| "SEE RECORD" or another entry that names no land | 33,451 "SEE RECORD" (22%; 14,135 in the vendor's index, 19,316 in the index books), plus "SEE INSTRUMENT", "MULTIPLE PROPERTIES" and references |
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
