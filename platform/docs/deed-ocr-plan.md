# Reading every deed image (OCR plan)

Goal: turn every page the county clerks deliver into searchable text, at the lowest cost,
as fast as the drives arrive. Written 2026-10-06. Measured numbers are marked *measured*.
Everything else is an estimate to confirm.

## The size of the job

| | Estimate | Basis |
|---|---|---|
| Images, all 254 counties | ~100 TB (75–140) | `records_requests/deeds/storage_estimate_2026-10-06.csv` |
| Pages | ~1.1 billion | ~93 KB/page, from seven counties that gave both GB and page counts |
| Documents | ~270 million | ~4.2 pages per document (Cameron, Smith, Montgomery counts) |
| OCR text produced | ~1–3 TB | a few KB of text per page |

## Measured speed

A real Cass County warranty deed (3 pages, 300 dpi black-and-white Group 4 TIFF, the standard
county format), Tesseract 5.3 on this session's 4-core cloud VM:

- 1.1–2.5 s per page on one core; **2.26 core-seconds per page** with 4 pages in parallel (*measured*)
- Typed text read cleanly: grantor, grantee, consideration, the confidentiality notice. A handwritten date did not ("Abasust ust 2026" for a handwritten August).

At 2.26 core-seconds per page, the whole state is about **720,000 core-hours** of CPU work.
A newer dedicated server CPU is likely faster per core. The benchmark in step 1 replaces this
number before money is spent.

## What it costs, three ways

All prices are rough market rates, to be confirmed at purchase.

| Route | Compute cost for ~1.1B pages | Time | Notes |
|---|---|---|---|
| **Rented dedicated servers** (64+ cores, flat monthly rent) | ~$3–5k (about 16 server-months) | ~1 month on 16 servers, ~2 on 8 | Cheapest per core-hour; no per-GB transfer fees on most providers. Rent only while there is a backlog. |
| Cloud spot CPUs (AWS, GCP, Azure) | ~$7–15k | as fast as you scale | Easiest to scale up and down; watch data-transfer charges. |
| GPU OCR (PaddleOCR / docTR on rented GPUs) | possibly similar or lower | faster per machine | Not measured yet. Benchmark it in step 1 against the CPU number. |
| Paid OCR APIs (Google, AWS Textract, Azure) | ~$1.2–1.7 million | fast | Ruled out at this volume. Use them only for hard handwritten pages. |

## The real limit on speed is the counties, not the computers

The drives arrive over weeks and months. Kerr quotes 8–10 work weeks after payment, Bowie
copies one year at a time, and about 130 counties have not quoted yet. The plan sizes compute
to finish each county within a day or two of its drive arriving, and rents extra servers only
for the giants (Harris ~10 TB ≈ 110 million pages).

## Where the data lives

OCR has to run next to the images; moving 100 TB repeatedly is what gets slow and expensive.

- **Option A: datacenter (recommended to price first).** Rent storage servers in the same datacenter as the OCR servers. Upload each county once from the office, about 1 TB per 2.5 hours on a 1 Gbps line. Storage and compute sit together, and the portal server can sit there too.
- **Option B: office.** Buy a NAS (~120–150 TB usable) and run OCR on machines in the office. No upload, but buying enough CPUs to keep pace costs more up front than renting, and the hardware sits idle once the backlog is done.

## Handwriting and unindexed records

Tesseract handles typed pages well and handwriting badly (measured above). The pipeline scores
each page's OCR confidence and flags the low-confidence ones (mostly old handwritten books)
instead of trusting the text. Those pages wait for a second pass:

1. **Measure first:** count how many flagged pages there are per county once real drives are in.
2. **Then choose:** an open handwriting model on the same rented GPUs, or a vision-language model in batch mode on the first page of each document only (where grantor, grantee and date are). The cost follows from the count; do not guess it now.

For unindexed years, the first page of each document gets field extraction (grantor, grantee,
date, document type, legal description) so it joins the county's index table. Indexed years
skip this; their index already has the fields.

## The steps

1. **Build the OCR worker (software, no spend).** It reads an imported county
   (`platform/deeds/import_drive.py` output), splits multi-page TIFFs, runs Tesseract one
   process per core, and writes page text with confidence to Parquet under
   `$ACRE_DEEDS/<county>/<label>/ocr/`. It is resumable, packaged as a Docker image so any
   rented machine runs it with one command, and covered by a test suite in CI.
2. **Benchmark (about $20–50, needs approval).** Rent one CPU server and one GPU for a few
   hours. Run the worker on the Cass sample and the first county drive to arrive. This gives
   real pages per dollar for both routes and sets the final budget.
3. **Pick storage and compute (needs approval).** Option A or B above, using the benchmark.
4. **Run as drives arrive:** import, then OCR, then the index joins the parcel table. Rent extra servers only for Harris and the other metros.
5. **Second pass on flagged pages:** handwriting and unindexed first pages, after step 4 shows how many there are.
6. **Full-text search** over the OCR text, so the portal can find a name, a survey or an abstract number across every county.

## Rough total budget (all 254 counties)

| Item | Estimate |
|---|---|
| OCR compute | ~$3–15k one-time (route-dependent; benchmark sets it) |
| Storage, 120–150 TB | ~$600–1,000/month rented, or a one-time NAS purchase |
| Handwriting pass | unknown until flagged pages are counted |
| County purchase prices | separate (the price sheet) |

Nothing in steps 2–5 is bought or rented without Ethan's approval.
