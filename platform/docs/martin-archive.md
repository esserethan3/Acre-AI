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
citation of another record ("recorded in Volume 982, Page 99"), are not stamps.

**Printed page numbers.** The index cites a book's printed page. The numbers read off the pages are
trusted where they form the longest chain rising with the position (a digit misread on a run of pages,
452 for 152, cannot join it); between two trusted numbers whose difference equals the difference in
position, the pages are numbered by count; a misread that fits the order but breaks the count is set
aside. Where no numbers are printed (the modern OPR volumes) the position is the page, and the anchor
says so.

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
("Scan →") and lists the archive instruments placed on it. None of this is a title opinion: an instrument
states what it states; whether it is in force today is not decided here.

## Verification

`platform/etl/test_archive.py` (in CI, with tesseract and poppler): page counting by range, one page
taken out of a volume pixel-identical, the page classes, duplicates, blank by image, interrupted and
resumed files, instrument boundaries, the stamp rules, index-anchored division, printed-page mapping
including a repeated misread digit, field and clause extraction, the queue for uncounted files, tract-link
statuses, the archive search, coverage and export. The portal views were checked end to end in a browser
on the volumes read (search, a document with its index entry, land links, citations and scan, the page
view, a tract's documents with scans, the review queue, coverage by volume, the JSON report).

Machine accuracy is measured against hand-checked reference pages, kept apart from automated checks;
agreement between two machine readings is not counted as verification.

## Known limits and what would change them

- **Handwriting.** The local reader does not read cursive (tesseract's mean confidence on the 1880s
  volumes is about 31; TrOCR invents text). Those pages are kept as `handwriting_unreadable`, viewable as
  scans, found through the index books (already read in full). Reading them needs either an authorized
  model API run (as the index books were) or people.
- **Storage.** The results are committed to the repository, about 1.6 KB a page for the readings and
  0.4 KB a page for the instruments: on the order of 2 GB for the whole delivery. The scans themselves
  stay on the share and are fetched a page at a time for the viewer. If the repository should not carry
  that, the results need a durable home of their own (a bucket or the portal's own disk).
- **Throughput.** About 3,200 typed pages an hour on 4 workers; handwritten and plat pages take 3 to 10
  times longer each. The whole delivery is several hundred CPU-hours: it advances one cycle at a time.
