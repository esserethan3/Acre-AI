# What was checked against the scans, and by whom

All checks on this page were made by the assistant (Claude) looking at the page images in the portal on
16 October 2026. None of them is human review, and none is a title examination. The portal labels every
one of them "Assistant visual check (Claude) against the page image; not human review".

The source of these checks is `data/records/martin/dossiers/sec70-blk-b/checks_source.json`.
`platform/video/martin/checks.py` places each value on the page lines that hold it and writes
`checks.json` and `findings.json`.

## Instruments compared with their page images

| Instrument | Pages (PDF = printed) | Values compared | Result |
|---|---|---|---|
| Mineral deed, Deed Records 55 p.247 (signed 25 Oct 1948, filed 30 Oct 1948) | DR 55 pp.247–248 | instrument; interest conveyed (190/960ths, words and figures); land (N/2 & SW/4 of Sections 69 and 70, Block B, Bauer & Cockrell); acreage as stated (960); existing-lease clause; signed; filed; recorded | all match the scan; the deed names no lease |
| Oil, gas and mineral lease, OGL 15 p.154 (made 13 Sep 1948, filed 19 Oct 1948) | OGL 15 pp.154–157 | instrument; made; land (SW/4 Section 70, Block B, Bauer & Cockrell); acreage as stated (160); primary term (ten years); royalty on oil (one-eighth); filed; recorded | all match |
| Release of oil and gas lease, OGL 30 p.23 (executed 14 Oct 1958, filed 18 Oct 1958, Instrument No. 1189) | OGL 30 pp.23–24 | instrument; lease released (dated 13 Sep 1948, volume 15 page 154); land (SW/4 Section 70, Block B); acreage (160.00); executed (Getty Oil Company, Mission Corporation); filed; recorded | all match; the release gives the lessee's initials as R. E. where the lease reads R. B. |
| Oil, gas and mineral lease to Pan American Petroleum Corporation, OGL 42 p.162 (made 27 Jan 1966, filed 25 Feb 1966, Instrument No. 212) | OGL 42 pp.162–163 | instrument (Producers 88 form); made; lessee; land (N/2 & SW/4 Section 70, Block B); acreage as stated (480); primary term (5 years, written by hand); royalty on oil (one-eighth); delay rental ($480.00); acknowledged; filed; recorded | all match; the machine transcription does not read the handwritten 5 |

### Lines of the county index compared with the page image

| Index entry | Result |
|---|---|
| Index book 7 DIRECT (1948–1951), p.53, line 7 (→ Book 55 p.247) | land, acres (960), kind (Min. D.), filing date (10 30 48), book and page (55, 247) match. The instrument date (10 25 48) is on the page but not in the machine reading. |
| Index book 7 DIRECT, p.53, line 8 (→ Book 55 p.248) | The land column is ditto marks under line 7, so it repeats line 7's land. The machine reading gave "N/2 of SW/4 …", which is recorded as differing; the register uses the land as written. |

## Placed by hand

The machine transcription reads some lines poorly or not at all: handwriting and the clerk's filing
stamps. For the 1966 lease's acknowledgment and filing stamp and the 1958 release's filing stamp, the
highlight box was placed by hand on the page image, and the portal says so beside each value.

For the same reason, covers over individuals' names were placed by hand on two handwritten notary
signatures and seals (OGL 42 p.163 and OGL 30 p.24). All other covers are automatic: any line that
carries a word of the name of an individual party is covered. The parties counted are those of:
- the instrument shown;
- every instrument the index places on its pages or the six pages before them;
- every instrument it cites or that cites it;
- notary lines.

## Findings shown in the film (each with its page and lines)

1. 1948: a fractional mineral interest in the N/2 and SW/4 of Sections 69 and 70 (DR 55 p.247)
2. 1948: the SW/4 of Section 70 leased for a primary term of ten years (OGL 15 p.154)
3. 1958: the 1948 lease of the SW/4 released (OGL 30 p.23). The release cites the lease by date and by
   volume and page, and the portal resolves that citation.
4. 1966: the N/2 and SW/4 of Section 70 leased to Pan American Petroleum Corporation (OGL 42 p.162)
5. The 1966 lease's royalty on oil: one-eighth (OGL 42 p.162)

## Read by machine only, not checked

- **The rest of the register.** Every other instrument in the register at the stage "read" was read
  and divided by machine and has not been compared with its scan. This includes:
  - the other 1948–1950 mineral deeds;
  - the other 1966 leases in OGL 42;
  - the 1967 release in OGL 44.
- **Ties to the section.** An instrument "tied by its own description" was tied by the machine
  reading of its land description, not by a check.
- **Railroad Commission records.** The wells, laterals, permits and P-16 acreage designations are
  shown as the Commission serves them (retrieved 16 October 2026). They were not compared with any
  instrument.
- **Appraisal values.** These are the StratMap 2026 roll values, as published.

## Errors the checks found and what was changed

- **The 1966 lease was located at the wrong page.** The reconciler had counted page numbers from
  stray digits in a volume whose printed numbers are mostly unreadable, and put the lease at PDF
  page 496. It now ignores lone digits after a volume's first pages and takes the position as the
  page when too few numbers were read. OGL 42 went from 86 anchored index entries to 450.
- **Entries from another book of the same number were anchored.** Entries from the 1930s index
  ("book 42" of the 1937 Deed Records) were anchored in the 1966 lease volume. One of them cut the
  lease short at p.163. An entry filed outside a volume's own years is no longer anchored there.
- **A badly read filing stamp didn't end the instrument.** The next instrument on the page then
  swallowed the lease's last page. Such stamps are now recognised.
- **The release's citation was marked "another county".** "Martin" had been read as "Mertin". A
  county name one letter off is now taken as the county.
- **The section has four appraisal accounts, not three.** Account -000006 was missing from the Acre
  parcel index.
