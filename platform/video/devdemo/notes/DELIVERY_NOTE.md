# Delivery note: Acre AI developer demonstration

**Film:** *What could we develop here?* A developer's walk through one Hill Country ranch, with four contrasts and a
separate example of recorded county documents. 1920×1080, 33.6 minutes, 11 chapters (MP4 chapter markers), burned-in
captions plus SRT/VTT caption files, and a complete spoken transcript. Product screens were captured from the running
portal on 2026-10-27 in developer presentation mode; the voice is synthesized (Kokoro, `af_heart`).

The picture is captured at 1920×1080: the stage is drawn at 1600×810 CSS px with a device-pixel ratio of 1.2, each frame
is captured at that resolution (1920×972), and the assembler adds a 108 px caption band. Portal screens were captured at
twice their on-screen size and rule books rendered from their PDFs at 200 dpi; the largest enlargement anywhere in the
film is about 1.4 output pixels per captured pixel. The supplied *hill-country-ranches-720p* reference file is 910×512.

**Correction, October 28.** The copy first delivered (00:59 UTC on October 28) did not meet that. Its frames came out of
the recorder at 1600×810, because the capture call it used returned CSS pixels, and the assembler scaled them up to
1920×972. The recorder now captures device pixels and stops if a frame comes out any other size. The whole film was
recorded again from the same scenes, narration and timing; the new take matches the reviewed one frame for frame (the
same 10,499 frames at the same times, every narrated line within 3 levels in 255 of the old picture once scaled to its
size). Every file listed below replaces its earlier copy.

## Properties

* **Primary:** Burnet County appraisal account B0713-0000-00103-000: 15,452.0 ac on the 2026 roll, 15,461.5 ac
  mapped, unincorporated, owner shown as an entity (names withheld by the product's rule).
* **Contrasts:** Travis 0501060123, Gillespie A0511-0023-000000-00, Real A0-53-11-00002, Blanco 26870000001323001.
* **Substitution:** the earlier film's Hays tract (10-0368-0003-00000-8) was replaced. Its roll records no legal
  acreage, and its outline (about 4,670 ac) is five pieces with a public road through it: too uncertain to analyse.
  The Travis tract (2,208.0 ac, roll and outline within 1.4%) had passed the earlier film's screen. It adds the contrast
  the others lack: no groundwater district (the rule of capture) and Travis County's water-availability rule.
* **Blanco** stays in the comparison with its lot counts **held**: 2,359.5 ac on the roll against 3,036.7 ac mapped,
  22% apart, until a survey or the deeds settle the acreage.

## What was added

The earlier film covered creeks, hills, well reports and nearby transmission. This one follows the developer's question
through the product:

1. **Identity and records status:** the appraisal record with its source and date, the parcel-map change since 2024
   (11,500.7 ac then), OPRs introduced in plain words, and the tract's records panel showing that Burnet's clerk records
   are quoted but not purchased. The records desk shows the 41 original surveys the outline crosses and an empty
   documents tab.
2. **Land:** floodplain, wetland, grade and pipeline corridors counted once each, with the corridor width labelled as an
   assumption; screened acreage (12,895.1 ac) explicitly not called buildable; 1,279 pieces, the largest 7,604 ac; four
   NID dams (three high-hazard, poor, 1951); the LCRA water-quality zone, labelled as held but not yet on the tract page.
3. **Access:** RM 2341 frontage measured on the map, the three-piece outline and the 40-ft strip between the large
   pieces, and why a mapped road is not legal access; county street standards and trip generation.
4. **Recorded documents (Martin County, kept apart):** index match labels; a 1949 right-of-way deed (machine
   transcription, labelled); a 2015 conditional right-of-way dedication (recorded scan); a 2015 deed of trust and its
   partial release; each closed with the pattern *finding → document → passage → basis for the link → what it means →
   still open*. Searching the acquired coverage before summarising found a 2021 release of lien naming the same section
   (its volume is delivered but unread) and no later release or final route for the dedication among the instruments the
   index places on the section.
5. **Water:** reports placed and counted by the driller's coordinates; one report opened as filed; test methods (jetted,
   estimated, pump) and how each figure was written (the desk's 39 "pumping tests" are the 44 pump tests less the 5
   written as "at least", a range or zero), with pump-test durations and drawdown; older against newer reports;
   aquifers and formations; observation-well levels and the county trend; modeled available groundwater as a county
   total; water quality with dates and a non-detect read as a non-detect; the district's exemptions, permit by rule,
   spacing and caps; Burnet's Appendix G certification; the four things not to confuse (reported production,
   authorized use, sustainable supply, a service commitment); creeks, a water right and the drought record.
6. **Wastewater, power and services:** no sewer provider and no outfall within five miles; the mapped soil; county lot
   rules and the LCRA septic zone; permits only after the plat; the electric territory as a candidate, not a commitment;
   straight-line distances labelled; broadband stated as not read.
7. **Scenarios and costs:** the lot card's acreage walk, each water and wastewater path under the county's rule (the
   public-water path not computed: no provider is assumed), preliminary scenario yields with their conditions, and the
   plat fees; no construction costs, because none are verified.
8. **Comparison, coverage and handoff:** the compare view (acreage basis, screened acreage, water and district, provider
   certainty, power, frontage, assessed value, clerk records, scenario yield, checklist), Gillespie's rule opened from its
   cell, today's coverage map and Martin's stages kept apart, the plan in Acre AI's own words labelled as a plan, the
   fact memo export, the evidence checklist and the follow-up list.

## Corrections carried from the earlier film

* **Relief.** The earlier film's "rise" was the span between the 0.5th and 99.5th percentile cells while its endpoints were
  the lowest and highest cells. This film states the low-to-high figure with its endpoints for Burnet: 1,001 to 1,604 ft,
  **603 ft** (the earlier 562 ft was the percentile span). The same correction for the other four (low-to-high against the
  earlier percentile figure): Blanco 375 (301), Gillespie 320 (287), Hays 396 (359), Real 753 (663).
* **Blanco acreage** quarantined as above.
* **Wording.** "Ground to build on" is now "screened acreage", with "screened is not buildable". "The cooperative confirms
  service" is now "no service response is on file; the next step is a line-extension and capacity request". The claim
  about distribution lines is not repeated: the sources used (HIFLD) map transmission lines and retail territories, not
  distribution lines.
* **Search universe and selection.** The earlier film's "every tract" meant every parcel of 2,000 ac or more (the roll's
  legal acreage, or the drawn outline where the roll has none) in the portal's index of sixteen Hill Country counties, a
  snapshot of TxGIO StratMap parcels. A ranch held as several accounts counts as several parcels, and counties outside
  the sixteen were not searched. Its counts are of drillers' **reports**, not unique wells. Ranking by the number of
  high-yield reports within 2 miles can favour large tracts and tracts beside dense subdivisions, so it is not used here. This film
  names its tracts and the reason for each, and ranks nothing.
* **"As filed."** The well report is shown as TWDB's viewer serves it, and Acre AI's table is called a summary of it.

## Records coverage actually demonstrated

* **Hill Country tracts:** none has recorded documents in Acre AI. The stages shown: Burnet quoted; Travis and Blanco
  quote pending; Real acknowledged; Gillespie requested with no reply recorded. All five are from the request tracker
  as of 2026-10-17.
* **Disclosure:** party names, addresses, amounts, signatures and the clerk's printed name are covered on the scans;
  the reader's machine readings of signature, notary and contact blocks are withheld; public bodies stay visible.
* **Martin County** is the one delivered archive. It holds 52,155 files and an index of 316,486 instruments through
  August 2026. So far 1,496,730 pages are counted, with 49,347 files still to count; 302,353 pages are machine-read;
  links are built for 460 tracts; and 0 have been checked by a person. On the example tract the film shows the index
  (132 instruments: 28 exact, 1 abstract-only, 103 name-only), one machine transcription (DR 56/343) and two recorded
  scans (OPR 482/321 and 482/315). It also names three further instruments by their index entries only.
* **Statewide:** of 254 counties, 157 have quoted, 19 quotes are pending, 11 have acknowledged, 13 replied with a
  question or form, 47 have no reply recorded and 5 offer no bulk copy. Bexar is ordered and Martin delivered.
* **Not held for any featured tract:** recorded water, wastewater, drainage or utility easements; shared-well
  agreements; private restrictions or plat notes. The film's water and wastewater evidence comes from districts,
  agencies and drillers' reports, shown under their own sources, and the pipeline corridors are measured with an
  assumed width until their recorded grants are read.

## Features omitted, and why

* **Runsheet and chain-of-title check:** real in the records desk, but the developer presentation withholds them,
  because they are built on the same analysis payload as the oil-and-gas lease analysis. Exposing them would need a
  scrub of that payload; that was not done for this film.
* **Archive tract history:** for the Martin example, the instruments read so far are almost all oil-and-gas assignments
  and financing, and they carry private names and addresses. It is outside this film.
* **Not narrated, for time:** natural-language search, the aerial change detection (2012 to 2022), building pads,
  hazards (wildfire fuels, severe weather, NRI, radon, geology, levees), ACS housing, tax rates, county water use,
  pumpage and planning detail, stream gauge, springs and reservoir. All of these are on the tract page and in the memo.
* **Not available:** a utility's demand, peak, losses and connection or impact fees (no provider at the tract);
  construction unit costs; the broadband layer (not loaded on this server); a will-serve or electric service response
  (none on file).
* **Excluded by design:** scores and ranks, asking prices and Acre's own valuations, and oil, gas and mineral subjects.

## Portal changes made while producing the film (presentation only, tests passing)

* County rule items shown in words on the tract page and in the fact memo, not as rule-file keys. A lot rule shows its
  minimum lot and density cap apart; Gillespie's encoded 8 is the "acreage ÷ 8" cap, and its minimum lot is 6 ac.
* The memo's acreage row uses the measured outline (15,461.5 ac). The geometry, slope and electric-service lines were
  reworded; road and town distances are labelled straight-line; a missing page image shows a placeholder.
* The groundwater-evidence line now says it is measured from the tract's centre point: on this tract two observation
  wells lie inside the outline but more than 2 miles from the centre.
* In privacy mode the records desk's transcription view also blurs a line that names a person by initials and surname
  when the index does not name them (a prior grantor a deed cites); compass bearings and original-survey names stay
  readable.
* The fact-memo PDF finds the host's browser. The records-desk header counts only the instruments its list shows, and
  the reader places highlight boxes on legal-size pages.

## Material unresolved limitations

* No county clerk records are held for any Hill Country tract. The Burnet deed, easements, plats, restrictions and
  liens remain open questions for a title company.
* The 1949 deed's page image is on the delivery's share drive, which this server could not reach. The film shows the
  machine transcription and labels it so.
* Machine readings of Martin documents are unreviewed, and the 2021 release of lien is unread, so the 2015 lien's
  status is open.
* Lot counts are preliminary scenario yields with open conditions: legal access, water (the aquifer test and
  certification), wastewater, electric service, title and survey, clerk records and plat approval.
* Water-quality and observation-well summaries were drawn for the film from data Acre AI holds (the TWDB GWDB download
  of 2026-10-27). The tract page itself shows the nearest-well line.
* 28 drillers' reports filed in 2025–2026 are on TWDB's map service but not yet in its full download, so their test
  details are not read.

## Files

| File | What it is |
|---|---|
| The player page: https://claude.ai/artifact/RW6edxHwTN2mFWrKH2D4ZQ | **The film to share as a link.** The film in 15 parts played as one, with one seek bar, the chapters and the transcript; `#chapter-5` on the link starts at a chapter. Private until shared from the page's Share menu. |
| `acre-ai-developer-demonstration-1080p.mp4` (183 MB) | **The copy to send as a file.** 1920×1080, 30 fps, H.264, captions burned in, stereo voice, 33:36. The page's parts are cut from it. |
| `acre-ai-developer-demonstration-master-1080p.mp4` (310 MB) | The master: the same picture at a higher bit rate, with a soft English caption track and chapter markers (an opening and the 11 chapters). Its voice is a mono track; some phone and in-app players have played files like it with no sound, so send the copy above. |
| `acre-ai-developer-demonstration.srt`, `.vtt` | The captions as files: 329 cues, timed from the final narration. |
| `acre-ai-developer-demonstration_transcript.md` | Every spoken line with its time, by chapter (5,022 words). |
| `acre-ai-developer-demonstration_chapters.txt` | Chapter start times. |
| `acre-ai-fact-memo-burnet-B0713-0000-00103-000.pdf`, `.html`, `.md` | The fact memo exported from the portal and shown in chapter 11 (31 pages). |
| `SOURCES_AND_COVERAGE.md` | Sources and vintages by chapter, and county clerk records coverage stage by stage. |
| `COVERAGE_CHECKLIST.md` | The internal checklist of Acre AI's features against the Burnet tract and the film. |

## Final checks on the delivered files

* Every figure the narration states is asserted at build time against the portal payloads saved on recording day; a
  changed payload stops the build.
* One frame per narration line (183) was reviewed across the whole film. The review found a camera that ran past its
  capture, a person's name in a deed transcription, the clerk's printed name on a certificate, rule-book crops and
  camera edges that cut through a line of type, a pump-test summary that left out the 3 tests with no time given, and
  callouts, labels and legends that arrived early, sat over a highlighted row or were missing when their figure was
  spoken. Each was fixed at its source and the affected scenes were recorded again.
* Captions: 329 cues, no overlaps, at most 122 characters and 19 characters a second. Measured from each finished
  file's own audio, the voice begins within 0.06 s of all 183 captions that start a spoken line. The SRT, VTT, burned
  captions and transcript carry the same words.
* Audio: the voice is normalised to −16 LUFS (master −16.2, the copy to send −16.3), with true peaks of −1.3 and −3.8 dBTP.
* Both MP4 files decode end to end without an error.
* The player page was played locally from its own 15 parts: across a part boundary without a stop, to a chapter in the
  middle of a part, and to the end. A server that will not answer byte ranges gets the part fetched whole; that path was
  tested too.

Nothing was purchased, no records request or email was sent, nothing was published externally, and no Martin archive
processing was resumed. Originals and the earlier film's assets are unchanged.
