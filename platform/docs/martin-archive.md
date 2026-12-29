# Martin County: the delivered archive, page by page

Every file and page the county delivered (LGS, through the OneDrive share in `ACRE_LGS_LINK`),
read on this machine with local tools only, kept with its evidence, and searchable in the
portal under **Land records → Martin delivered archive** (`#/records/archive/Martin`). No paid
OCR or model API, no new external storage: the share is read and never written to.

The live numbers are in `data/records/martin/pages/_status.json`, `data/records/martin/manifest/summary.json`,
`data/records/martin/reconcile/summary.json`, `data/records/martin/links/summary.json`, and together in the
portal's machine-readable report, `GET /api/archive/Martin/report.json`. This page says how they are made
and what each state means; it does not claim a number that those files do not.

## The pipeline

| Step | Module | Writes | What it does |
|---|---|---|---|
| 1. Manifest | `platform/etl/lgs_manifest.py` | `manifest/files.jsonl`, `summary.json` | Lists every file on the share (path, bytes, the drive's quickXorHash, a stable source id `S` + sha1(path)), counts PDF pages by byte range (the page tree, never the whole file) and TIFF frames by their image directories. Same size and checksum = an exact duplicate file, linked (`dup_of`), not deleted. A file whose count could not be read keeps the error; the ~49,000 small one-page TIFFs are counted when read. |
| 2. Pages | `platform/etl/lgs_ocr.py` | `pages/<series>/<source_id>.jsonl.gz` | Every page of every file: the native scan image (`pdfimages`, or the TIFF frame), its pixel hash (a repeat anywhere in the delivery is recorded as a duplicate of the first reading), its ink (a page is called blank only by its image), tesseract 5 (LSTM, 300 dpi, text with line boxes and confidence), a rotation retry, the printed page number in the margin. Born-digital index prints are read from their text layer. Each page lands in exactly one state (below). |
| 3. Index anchors | `platform/etl/lgs_reconcile.py` | `reconcile/anchors/<source_id>.json.gz` | Locates the county's index entries (return logs 1993 on, index books before) in each volume read: the volume's printed page numbers mapped to positions, the page confirmed by a party the index names. |
| 4. Instruments | `platform/etl/lgs_extract.py` | `docs/<series>/<source_id>.jsonl.gz` | Divides each volume into instruments at the index's pages (by text where no entry is located), and extracts what each states, every value tied to its page and lines. |
| 5. Both ways | `lgs_reconcile.py --summary` | `reconcile/index_links.jsonl.gz`, `unindexed.jsonl.gz`, `summary.json` | Each index entry: located where, or why not. Each instrument without an index entry. |
| 6. Links | `platform/etl/lgs_links.py` | `links/xrefs.jsonl.gz`, `tracts.jsonl.gz`, `review.jsonl.gz`, `summary.json` | Citations between instruments, instruments to tracts, the review queue. |
| 7. Portal | `platform/portal/docarchive.py` | `cad_local/archive/Martin.sqlite` (a cache, rebuilt from the files above) | Search, document and page views, coverage, review queue, tract timelines. |

One cycle runs steps 2–6 and commits the results:

    export ACRE_LGS_LINK='<the share link>'
    platform/etl/lgs_cycle.sh Martin 1.6 4        # read pages for 1.6 hours on 4 workers, then 3-6, commit, push

A cycle can stop at any point. A page is written to `cad_local/ocr_work/<source_id>.partial.jsonl` as soon
as it is read; a file is written to `data/records` only when every page is in, then its downloaded copy is
deleted. Run the cycle again and it resumes at the next unread page; a page that failed is tried again up
to three times, then stays `failed` (it is never dropped). Before each file the free disk is checked
against its size; the run stops cleanly rather than fill the disk. The queue takes files already begun
first, then Official Public Records, oil and gas leases, deed records, deeds of trust and the smaller series,
the per-page TIFF folders after the PDFs of their series (so a TIFF that repeats a PDF page is recorded as
its duplicate) and the index prints last.

Nothing runs between cycles unless a cycle is running: there is no hosted worker. In a session the cycle is
started as a tracked background job and started again when it finishes.

## Page states (each page in exactly one)

| State | Meaning |
|---|---|
| `transcribed` | Read as typed text: 25 words or more, mean confidence 70 or more, at most 30% of words low |
| `partial` | Text read, but too short or too unsure to call it read whole |
| `handwriting_unreadable` | The local reader cannot read it (cursive: mean confidence under 50, most words low). The machine text is kept, marked unreliable; the scan is in the viewer |
| `image_mostly` | A drawing, plat or image with little text: for visual review |
| `blank` | No ink on the image (under 0.4% dark pixels) and almost no text |
| `duplicate` | The same scan (pixel hash) as a page read elsewhere; links to it |
| `failed` | Could not be read after three tries; the error is kept |

Pages not yet read are "awaiting". Files whose page count is not known are counted apart, and while any
remain no page total is called complete.

## Instruments

**Boundaries.** Where the index has been located in a volume, an instrument begins at the page its entry
gives and runs to the next entry's page. Since 1993 each instrument begins at the top of a fresh page; in
older books one may begin under the filing stamp of the one before, and the division within the shared
page is taken there. The index books list an instrument once under each party; entries at one page that
share a party, or a kind, are one instrument with several entries. A title after a filing stamp inside a
range is listed as a possible instrument the index does not list (the review queue), not split off. Where
no entry is located (pages before the first, volumes the indexes do not cover) the text decides: a title
line or KNOW ALL MEN starts an instrument, a filing or recording stamp ends it, and a boundary without both
is marked uncertain. The confidentiality notice printed at the head of modern instruments, and a
citation of another record ("recorded in Volume 982, Page 99"), are not stamps; a stamp read badly
("INSTRUMENT No ... COUNTY CLERK", "A.D. 19 66 AT ... O'CLOCK") still is.

**Printed page numbers.** The index cites a book's printed page. The numbers read off the pages are
trusted where they form the longest chain rising with the position (a digit misread on a run of pages,
452 for 152, cannot join it); between two trusted numbers whose difference equals the difference in
position, the pages are numbered by count; a misread that fits the order but breaks the count is set
aside. Where no numbers are printed (the modern OPR volumes) the position is the page, and the anchor
says so. Past a volume's first pages a lone digit is a fragment of the text, not a page number, and a
volume where too few numbers were read is taken by position (OGL 42, 1966: 50 "numbers" read on 532
pages, nearly all fragments; counting by them had put page 162 at position 496). Numbers that restart
run after run below numbers already passed are the documents' own page numbers (an amendment's pages
10-37 in its header, an exhibit's 10-24), not the volume's; where such runs hold a quarter of what was
read, the volume is taken by position. OPR 718 (2019) had been counted by its documents' numbers: a
14-page special warranty deed was given 285 pages and 422 citations, and 37 of the volume's 90 index
entries were anchored, none confirmed by a party on the page. Taken by position, all 90 are anchored and
confirmed. Of the 70 volumes read when this rule was added, OPR 718 is the only one it changes.
Two more kinds of number are not page numbers. The modern volumes print each instrument's number at the
top of its pages (183503 read as 3503); such numbers rise through the volume like page numbers, but a
volume is one file and its pages are hundreds, so a number more than twice the file's page count is set
aside (OPR 625, 2018: 4 of its 142 index entries had been anchored, none confirmed; now 142 anchored,
141 confirmed). And a page number is printed once in a volume: a number read on three pages or more is
a form's own text (OPR 1021, 2024: "15" on 44 pipeline easements; 2 of 87 entries anchored before, 87
now, 86 confirmed). Compared volume by volume against the rule before, no other volume changes.
The stamp's hundreds digit can also be misread on runs of pages (OPR 202: 418, 424, 459 ... read on
pages 118 to 196, and 213 to 298 on pages 313 to 398) or lost (93, 64, 70 on pages 593, 764, 770).
Such misreads rise with the pages, so they join the chain and carry whole stretches of the volume to the
wrong place: 97 of OPR 202's 180 index entries found no page, and its instruments swallowed their
neighbours (a will given 176 pages). Where one count holds for the most numbers read (the position plus
the same offset, at least a quarter of them), a number that differs from that count by whole hundreds is
taken as that count's page, and the anchor says what was read ("printed number read as 418, taken as
118"). OPR 202 now has 172 of its 180 entries anchored, 169 confirmed by a party on the page (83 and 59
before). Of the 111 volumes read when this rule was added, four others change, all for the better:
DR 56 (287 anchored, 278 confirmed, to 478 and 464, of 499 entries), OPR 204 (129/77 to 176/122 of
199), OPR 118 (153/151 to 170/169 of 176) and OPR 123 (130/127 to 156/153 of 168).

**Which book of that number.** The index books cite "book 42" for the Deed Records of 1937 and for the
Oil and Gas Lease Records of 1966 alike. An entry is anchored in a volume only if its filing year falls
within three years of the volume's own years: the densest six-year run of the entries confirmed in it
(an entry without a year takes its index book's years).

**What is extracted.** Dates by kind (executed, acknowledged, filed, recorded, effective; the kind is the
words near the date, or "kind not stated"), consideration as written (never called a price), money with
what the text says it is (a note's principal is not a balance), acreage as stated, the land
(section, block and township, survey, abstract, labor and league, lot) through the index's own parser,
volume-and-page and instrument-number citations (with the county when another county's records are
cited), case numbers, parties by role words, and clauses (royalty with its fractions as written,
reservation, exception, term, pooling, depth, surface use, water, access, restriction, warranty,
security, maturity, release, assignment, pipeline, dedication, judgment). Every value carries its page,
lines, the reader's confidence on those lines, the rule that found it, and review status "machine, not
reviewed". Text is kept once, with the pages; an instrument keeps the line spans.

## Links

| Link | Statuses |
|---|---|
| Index entry → scanned instrument | `confirmed` (a party named in the index is on the page), `page_located` (the page by number only), `pending` (volume not read yet), `page_not_found`, `not_delivered`, `no_reference` |
| Citation → instrument | `resolved` (series as written, or inferred and said so), `page_not_found`, `not_read_yet`, `not_delivered`, `other_county`, `not_located` (instrument numbers) |
| Instrument → tract | `corroborated` (its index entry's land and its own text both place it), `candidate` (one does, the other is silent), `conflict` (the index places it, the text names other land: to review), `names_only` (a party's name only: not a match), `same_survey_only` (with no index entry, its text names the survey but not the part: not a link) |

A tract's Documents tab opens the scan of each property-file instrument already located in the archive
("Scan →") and lists the archive instruments placed on it by filing date (the county index's, else the
instrument's own stamp). "History by kind of interest" groups them (minerals and royalty, leases and
pooling, conveyances, financing, liens and claims, releases, easements, probate, court) with what each
states in its own words: reservations, exceptions, royalty fractions as written, terms, each with its page. None of this is a title opinion: an instrument
states what it states; whether it is in force today is not decided here.

## Research packages

A research package (`data/records/<county>/dossiers/<id>/`, `platform/portal/dossier.py`) is one property's
register: `scope.json` names the land (section, block, survey words, abstract), its appraisal accounts
with their roll values and source, where the research starts, the collections searched and the search's
stated limits. The register is every county index entry whose legal description names the land, grouped
into instruments, each with its stages kept apart (indexed, pages located, read, checked against the
scan, tied by its own description), its source file and PDF pages, its citations both ways, and the gaps
(volume not read, page not found, citation not located, search limits). `checks_source.json` holds the
values compared with the page images, by whom and when; `platform/video/martin/checks.py` places them
on page lines (or a box placed by hand where the transcription reads a stamp or handwriting poorly) and
writes `checks.json` and `findings.json`. An index line can be checked too; where its land as written
differs from the machine reading, the register carries the land as written and keeps the reading.
`rrc.json` holds the Railroad Commission's wells, laterals, permits and P-16 tract tables as retrieved.

The package exports as a ZIP (`/api/records/dossier/<county>/<id>/package.zip`): `index.html`,
`register.csv`, `findings.csv`, `gaps.csv`, `scope.json`, `railroad_commission.json` and each located
instrument's original page objects, taken from the volume, not re-rendered. The privacy mode (`?privacy=1`)
blurs individuals' names wherever the portal prints them and covers the lines of a scan that carry one:
the parties of the instrument, of every instrument the index places on its pages or the six before, of
every instrument it cites or that cites it, notary lines, and covers placed by hand
(`checks_source.json` `privacy_boxes`) over signatures the transcription does not read. Since 2026-12-27
it also blurs them in what the platform itself writes and finds: the runsheet's effects, the analysis'
flags and leases, an instrument's fields and read text, probate and court records, a package's opening
text, findings and gaps, the passages of a search, a history and the review list, the words of a machine
title that are no instrument's, and a lease of the Railroad Commission's that bears a person's name.
Where nothing says whose names a page holds (one opened by itself, one not read or read turned, an
instrument beside which nobody is named), its text and its scan are covered whole. **A recording made
before that day may show names on those pages.**

## Verification

`platform/etl/test_archive.py` (in CI, with tesseract and poppler): page counting by range, one page
taken out of a volume pixel-identical, the page classes, duplicates, blank by image, interrupted and
resumed files, instrument boundaries, the stamp rules, index-anchored division, printed-page mapping
including a repeated misread digit, field and clause extraction, the queue for uncounted files, tract-link
statuses, the archive search, coverage and export. The portal views were checked end to end in a browser
on the volumes read (search, a document with its index entry, land links, citations and scan, the page
view, a tract's documents with scans, the review queue, coverage by volume, the JSON report).

Machine accuracy is measured against reference pages, kept apart by who made the reference
(`lgs_verify.py`); agreement between two machine readings is not counted as verification. People check
values in the document view (✓ correct, ✗ wrong with the value as the page has it, ? unsure); each check
is appended with who made it and when, never overwritten, and exported for the accuracy report as a
human review. Re-reading: `lgs_ocr.py --reread N` reads again up to N partial pages an older pipeline left,
taking each out of its volume by byte range; the first 40 gave 3 pages fully read and 37 still partial
(most partial pages are short: a signature page, an exhibit's caption), each keeping the reading it
replaced.

## Pilot measurements (2026-10-15, the first four volumes read whole)

Measured on this machine (4 cores, 16 GB; 4 tesseract workers, about 4 GB in use), from the per-page timings
kept with each reading:

| Volume | Pages | Pages an hour | Median seconds a page (one worker) | States |
|---|---|---|---|---|
| OPR VOL 1000 (2024, typed, clean) | 810 | 3,800 | 2.6 | 760 transcribed, 42 partial, 7 handwriting, 1 blank |
| OPR Vol 1 (1991, typewriter) | 860 | 3,160 | 2.6 | 778 transcribed, 64 partial, 18 handwriting |
| OGL Vol 14 (1948, typewriter, ruled book) | 640 | 2,370 | 5.9 | 584 transcribed, 54 partial, 2 handwriting |
| DR VOL 1 (1880s, pen) | 639 | 1,300 | 10.6 | 607 handwriting, 31 drawings, 1 blank |

Storage: 1.3 KB a page for the readings (lines with boxes and confidence), 0.4 KB a page for the instruments.
Over an estimated 1.2 to 1.4 million unique pages (the manifest's count is not finished; OPR alone is about
1,100 volumes of about 800 pages), that is on the order of 400 to 500 hours of this machine, and about 2 GB of
results.

**Accuracy against a reference reading** (`data/records/martin/verification/`, `lgs_verify.py`). The five
reference pages so far were read from the page image by the assistant in the session: a model reading, so the
comparison measures the local reader against another machine, not verified accuracy. No page has been
checked by a person yet; the portal's review records (below) are where that goes.

| Page | Machine state | Reference words found in order | WER | CER | Expected values extracted |
|---|---|---|---|---|---|
| OPR VOL 1000 p360, typed 2020s | transcribed | 100% | 0.00 | 0.00 | 2 of 2 (volume-page citations) |
| OPR Vol 1 p351, typed 1990 | transcribed | 99% | 0.36* | 0.36* | 1 of 1 (date) |
| OGL Vol 14 p332, typed 1948 | transcribed | 97% | 0.06 | 0.02 | 2 of 2 (filed date, lease date) |
| OPR VOL 1000 p147, a table printed sideways | partial | 37% | 0.63 | 0.58 | — |
| DR VOL 1 p341, 1885 cursive | handwriting | 3% | 0.98 | 0.71 | — |

\* the reference leaves out the handwritten marks and the clerk's check box, which the machine text includes;
they count as insertions. What the pilot showed and what changed because of it: margin marks on the ruled
1940s books clip first letters ("PILED" for FILED, now accepted as a filing stamp); a date's kind was taken
from the first cue in fixed order, so a filing date after a notary's block was called an acknowledgment
(now the nearest cue decides); ruled tables printed sideways read poorly with the page-layout mode (the
page is kept `partial` and in the viewer); cursive is not read at all.

## Keeping it running, and what survives

Each cycle is a foreground job of its session: nothing reads pages between cycles, and nothing continues
after a session ends. Any always-on machine with Python, tesseract 5 and poppler can carry the run instead:

    git clone <this repository> && cd Acre-AI && git checkout claude/real-estate-scoring-platform-ncahlg
    pip install -r requirements.txt python-docx==1.2.0 pypdf==6.19.0    # numpy, scipy, Pillow, openpyxl; docx and pypdf for the index loaders
    sudo apt-get install tesseract-ocr poppler-utils
    export ACRE_LGS_LINK='<the share link>'
    while platform/etl/lgs_cycle.sh Martin 2 4; do :; done   # each cycle reads for 2 hours, then commits and pushes

What survives a machine going away: every finished file's readings, the instruments, the anchors, links,
verification and manifest are committed to the branch at the end of each cycle. A file being read when the
machine stops keeps its pages in `cad_local/ocr_work/<source_id>.partial.jsonl` while that disk lives; on a
new machine it is read again from its first page. The duplicate-scan store and the portal's archive database
are rebuilt from the committed results.

### On a machine with more processors

The pages are independent of one another, so the run scales with processors, on one machine or several at once.
`lgs_bigrun.sh` runs rounds (an hour by default). Each round the machine pulls the branch and claims the files it
expects to read in the round (`lgs_claims.py`: `data/records/<county>/claims/<machine>.json`, sized by the pages an
hour it measured in its last round), and pushes the claim before reading; other machines skip files under another's
unexpired claim, and of two claims of one file in the same minute the earlier stands. The claim is dealt to the
machine's readers by pages; each reader downloads its next file while it reads one (`--prefetch`). Then it
assembles, reconciles, links and scores, commits and pushes. A claim lapses three quarters of an hour after its
round, so a machine that goes away (a session ended, a computer switched off) holds its files only that long. A
machine stops when the queue is empty, when what is left has been claimed by others for two hours, or after two
rounds in which it read nothing, and gives up its claims as it stops. The run logs that every machine appends to
merge by keeping both sides' lines (`.gitattributes`). `lgs_cycle.sh` is one such round with one reader.

    ACRE_LGS_LINK='<the share link>' platform/etl/lgs_bigrun.sh Martin 1 2 4      # 8 processors: 2 readers x 4 workers
    ACRE_LGS_LINK='<the share link>' platform/etl/lgs_bigrun.sh Martin 1 4 15     # 64 processors: 4 readers x 15 workers

A fresh machine first builds `cad_local/Martin.instruments.json` (the index the anchors need) from the
delivery's `OPR Index` and `Updated OPR Indexes` folders and the index-book readings in the repository. The
tract links need the property files (`cad_local/property_files`, built from the county's parcel file, not in
the repository); a machine without them keeps the tract links already committed and rebuilds the rest.

`gcp_startup.sh` does all of this on a Google Cloud VM (Ubuntu 24.04, the same tesseract 5.3.4). The share link
and a GitHub token are given as instance metadata (`acre-lgs-link`, `github-token`), never kept in the
repository; `readers` and `workers` size the run; the VM powers off when the run ends. A free-trial account
allows 8 vCPUs at a time (`n2d-highcpu-8`, readers=2, workers=4: about twice this session's rate, around the
clock); a paid account can use 64 (`n2d-highcpu-64`, readers=4, workers=15). Any other machine (a session like
this one, an office computer) can read beside it with the same script and its own `ACRE_MACHINE` name. On a
Windows computer, `wsl_setup.sh` does it under Ubuntu 24.04 (WSL): it asks for the GitHub token and the share link
once (kept in `~/.acre`, readable by that user only), installs what the pipeline needs, and reads with all the
processors but two.

## Known limits and what would change them

- **Handwriting.** The local reader does not read cursive (tesseract's mean confidence on the 1880s
  volumes is about 31; TrOCR invents text). Those pages are kept as `handwriting_unreadable`, viewable as
  scans, found through the index books (already read in full). Reading them needs either an authorized
  model API run (as the index books were) or people.
- **Storage.** The results are committed to the repository, about 1.6 KB a page for the readings and
  0.4 KB a page for the instruments: on the order of 2 GB for the whole delivery. The scans themselves
  stay on the share and are fetched a page at a time for the viewer. If the repository should not carry
  that, the results need a durable home of their own (a bucket or the portal's own disk).
- **Throughput and where it runs.** About 3,200 typed pages an hour on 4 workers, 1,300 for cursive. The
  whole delivery is on the order of 400 to 500 hours of a 4-core machine. In a session it advances one
  two-hour cycle at a time; finishing it needs a machine that keeps running the loop above (the smallest
  step: run it on a computer you already have; a hosted worker would be billable and needs your say-so).
- **Human verification.** No value has been checked by a person yet. The ✓ ✗ ? marks in the document
  view are where that starts; a few dozen checked instruments per record family would give the first
  measured accuracy that is not a machine's.
