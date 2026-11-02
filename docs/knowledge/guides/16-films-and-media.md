# Films and demonstrations

Acre AI's demonstrations are films **recorded from the running portal**, not mock-ups: every number on screen comes
from the portal as it stood at recording time, narrated by a local text-to-speech voice and assembled with captions.
Sources: `platform/video/README.md`, `platform/video/devdemo/README.md`, `devdemo/COVERAGE.md`,
`devdemo/notes/DELIVERY_NOTE.md` and `SOURCES_AND_COVERAGE.md`, `platform/video/ctx/README.md`, `hcranch/README.md`,
and `docs/video/<film>/README.md` (copied into `extended/` where named).

## The films (newest first)

| Film | Date | What it shows | Where |
|---|---|---|---|
| **Developer demonstration: water, infrastructure, subdivision feasibility and county clerk records** (~33 min, 12 chapters) | Oct 2026 (re-recorded at native 1920×972 and delivered 2026-10-28) | One Burnet County ranch taken through the developer's questions (what could be built, what supports it, what constrains it, what must be resolved first), four Hill Country tracts in the compare view, and a separate Martin County tract showing how recorded documents enter the decision. **No score, rank or asking price.** Three kinds of picture, each labelled: portal screens (developer presentation mode), documents cut from their own sources (private names, signatures and amounts covered in the picture), and drawings from the same data. | `platform/video/devdemo/` |
| Hill Country ranches: five ranches of 2,000+ acres | 2026-10-27 | each with a named creek, relief, ground to build on, strong water wells nearby and a transmission line close by — drawn on a purpose-built stage from public sources (not screen-recorded), with the drillers' own logs; no score, rank or price | `platform/video/hcranch/` |
| Central Texas: tracts of 2,500+ acres in eighteen counties (two films) | 2026-10-18 | land for large subdivisions and master-planned communities; no scores, no dollar ranges or Acre valuations, no oil/gas/mineral subjects | `platform/video/ctx/`, `docs/video/acre-ai-central-texas/` |
| Martin County: one section from the map to the original pages | 2026-10-16 | Section 70, Block B, Bauer & Cockrell Survey, A-346: the research register, the 1948 index line and mineral deed, leases and releases, RRC records, the exported research package | `platform/video/martin/`, `docs/video/acre-ai-martin/` |
| Hill Country subdivisions: eight tracts measured | 2026-10-13 | eight 500+ acre tracts in eight counties, and what clerk records add | `platform/video/hillcountry/`, `docs/video/acre-ai-hillcountry/` |
| Showcase: the best large tracts for development in Texas | 2026-10-13 | eight tracts, one per market, properties not scores (3D terrain, well logs, power) | `platform/video/showcase/`, `docs/video/acre-ai-showcase/` |
| Product demonstration (+ a Railroad Commission deep dive) | 2026-10-12 | one search from the question to the acquisition hand-off, in eight chapters; recorded at 2560×1440 with a caption band | `platform/video/demo/`, `docs/video/acre-ai-demo/` |
| Texas Hill Country walkthrough (statewide film); land records walkthrough | 2026-10-08 | a statewide search, then the Hill Country with three examples; the land records desk with live RRC data and the labelled sample instrument set | `platform/video/statewide/`, `landrecords/` |
| Burnet developer walkthrough | before 2026-10-09 | **purged with the Regrid data** | — |

## How a film is made

1. **The facts first.** `film.py` reads the saved portal payloads and **asserts every figure the narration states**
   (`facts.json`) — a number that does not match the portal stops the build.
2. **Screens.** `capture.js` logs into a portal running in developer presentation mode (`ACRE_PRESENTATION=developer`)
   and captures each shot in `shots.json`, locating the marks (highlighted words) on the page at capture time.
3. **Documents.** `docs.py` crops pages from their own sources (`docs.json`) — rule books from the publishers' PDFs, the
   state well report as TWDB's viewer serves it, recorded scans as the clerk's vendor delivered them — with highlights
   found by their own words and covers over private names. The names to cover live only in
   `cad_local/devdemo_covers.json` (gitignored); the tools refuse to run without it.
4. **Drawings.** `visuals.py` draws the maps and charts as SVG from the same data the portal reads.
5. **Voice.** Kokoro text-to-speech (voice `af_heart`), one WAV per line, local (`voice.py` / `tts.py`); `timeline.py`
   lays lines on the clock.
6. **Recording.** `hcranch/record.js` (shared) renders the stage (`stage.html`, `stage.js`) frame by frame in headless
   Chromium through Playwright, capturing **device pixels** (1920×972 for the 1600×810 stage at 1.2×) and refusing to
   record if a probe frame comes out another size.
7. **Assembly.** `ctx/assemble.py`: 1920×1080 with a caption band (burned-in captions + soft captions + MP4 chapters),
   H.264 CRF 18 master, loudness normalised to −16 LUFS; `ctx/transcript.py` writes the transcript; `.srt`/`.vtt` beside it.
8. **QA.** Contact sheets of every scene, caption timing checks (sync within 0.06 s on the developer film), loudness and
   true-peak measured, decode checks; defects fixed at the source and the scene re-recorded.
9. **Sharing.** `devdemo/share/share.py` makes the send copy (CRF 24, ~183 MB for the developer film, a keyframe in every
   pause between spoken lines) and cuts it, without re-encoding, into parts under 13.5 MB for a player page
   (`share/build_page.py`, `page.template.html`: the parts play as one film with chapters, transcript and `#chapter-N`
   links). The developer film's player page was published as a private Claude artifact; sharing it is the owner's choice.

## Rules for anything shown outside the workspace

- Owner names, mailing addresses, situs and legal descriptions are never on screen — ownership flags only.
- Private parties' names, signatures and amounts on scanned documents are covered in the picture; the TWDB report's
  owner and address blocks are covered.
- Developer films run in presentation mode: no score, readiness, rank or tier; no oil, gas or mineral business (a
  pipeline crossing a tract stays as a corridor); no Acre valuations.
- Sample instruments are fictitious and labelled as such in four places (banner, rows, page watermark, exports).
- Every figure keeps its source and date; a conceptual layout is labelled conceptual; "lead" is never "price".
- Private site locations from separate research pilots are never shown or published.
