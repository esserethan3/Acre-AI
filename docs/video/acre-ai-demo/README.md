# Acre AI product demonstration (2026-10-08)

A demonstration for land-development companies and their acquisition teams. It
follows one Texas land search from the question to the hand-off:

1. Find suitable land.
2. Understand the constraints.
3. Compare alternatives.
4. Investigate the records.
5. Decide what to verify next.
6. Hand the work to the acquisition team.

Every capability shown is a real interaction with the running portal, recorded live at
2560×1440. The main film (11:30) and an optional deep dive (1:06) are separate files.
Both carry burned-in captions, a soft caption track and MP4 chapters.

| File | What it is |
|---|---|
| `storyboard.md` | The narration line by line, with film timestamps. Each scene lists the exact portal actions and the result the portal showed |
| `feature-coverage.md` | The feature inventory. For each feature: where it lives, what works, its data status, coverage in the 9:23 film, the new demonstration, and main / deep dive / deferred / future. Also the strategies and the prioritised future list |
| `evidence-note.md` | Reconciled counts (142,582 parcels in 253 counties), searches, parcel selection, sources and dates, what is a sample, what the film does not claim, and the open limitations |
| `exports/` | The files the film downloads and opens: the acquisition memo PDF (Travis 0456180304) and the sample runsheet in Excel |
| `../acre-ai-demo.srt`, `.vtt` | The main film's captions |
| `../acre-ai-demo-deep-dive.srt`, `.vtt` | The deep dive's captions |

The MP4s are build output and stay out of git: one master at 2560×1440, and smaller
copies made from it for review.

## The film in eight chapters

| # | Chapter | Shows |
|---|---|---|
| — | Preview (0:00) | The outcome first: three tracts compared, the material water finding, the next task |
| 1 | The ask, and what it covers (0:28) | The Burnet ask exactly as given (>85) returns a genuine zero; the coverage counts reconciled; the Hill Country ask at 60 returns 22 |
| 2 | Why not, and what if (1:53) | Near misses stay near misses; a 65-point tract fails the holder gate; the scenario changes the question, not the land |
| 3 | One tract, on the map (3:06) | Travis 0456180304: the outline, the constraints measured on it, net developable acreage as an estimate, frontage that is not access, the survey and pipelines |
| 4 | Water and wastewater (4:29) | Who serves it, what that proves, wastewater proximity, wells on the tract, and two will-serve letters drafted (not sent) |
| 5 | What the score is, and isn't (5:57) | The components; financial 25 as a placeholder; the heuristic range; unknown inputs; readiness kept apart; the four strategies |
| 6 | Three tracts, three decisions (7:03) | Advance Travis 0456180304; hold Comal 780802000100 (wastewater); exclude Travis 0456080104 (holder gate) |
| 7 | From a record to a next step (7:58) | The real abstract match and pipelines, then a labelled sample: a mineral reservation followed to its page, OCR uncertainty, a missing reference, a draft copy request, and the runsheet opened in Excel |
| 8 | Hand it to the acquisition team (9:55) | A project, a monitored saved search, a note, a dated task, and the memo downloaded as a PDF and opened |
| — | The decision and what remains (11:05) | The end card: what the team knows, what remains unverified, the next decision, and the data credits |
| A | Deep dive (separate file) | Railroad Commission wells, permits and pay zones on Midland Section 13 |

## How it was made

- **Recorder:** `platform/video/demo/record.py` drives headless Chromium against the
  portal, on a fresh demo workspace (the portal started with its scratch database
  wiped).
- **Narration:** `platform/video/demo/narration.json` holds the script. The voice comes
  from `platform/video/tts.py` (Kokoro, `af_heart`).
- **Assembly:** `platform/video/demo/assemble.py` puts the scenes in film order and adds
  the caption band. The band carries the chapter and the data status ("LIVE …" or
  "SAMPLE INSTRUMENTS · FICTITIOUS PARTIES").
- **Speed:** recorded at half speed and played at double speed. Portal responses appear
  twice as fast as they were. The title card says so.
- **Preview re-take:** the 30-second preview was re-recorded on its own after the main
  take, on the same workspace, so that the task list appears only after the water line
  has finished. `platform/video/demo/splice.py` puts it in place of the first preview.
  The other scenes are the main take as recorded, with one edit: in chapter 7 the
  runsheet line started 4.5 s before the runsheet tab opened, so it was moved to start
  when the tab is on screen. The recorder now cues that line there.
- **Storyboard:** `platform/video/demo/storyboard.py` writes `storyboard.md` from the
  final edit.

### Fixes made while recording

These are presentation fixes found during recording. None changes data, scoring,
sample labels or qualification rules.

- **Empty strategy search.** It keeps its own columns instead of the data-centre
  readiness columns.
- **Search scenario lists.** For a strategy search they name the lots score and acreage,
  and the floodplain cap.
- **Site page layout.** A wide table in one column no longer squeezes the other or
  scrolls the page sideways.
- **Saving a search into a project.** The dialog sent the project id as text, which the
  server refuses, so the save failed. It now sends a number.

## Reproduce

```sh
# a demo portal on a scratch database
ACRE_DEMO_PASSWORD=... ACRE_PORTAL_DB=/tmp/v/portal.sqlite ACRE_REPORTS=/tmp/v/reports \
  ACRE_DOCS=/tmp/v/docs ACRE_REQUEST_FILES=/tmp/v/req python3 platform/portal/app.py --port 8320 &
cd platform/video
python3 tts.py demo/narration.json /tmp/demo_audio <kokoro model dir>
ACRE_VIDEO_AUDIO=/tmp/demo_audio ACRE_DEMO_PASSWORD=... python3 demo/record.py /tmp/take
# optional: re-record some scenes on the same workspace and splice them in
ACRE_ONLY=preview ACRE_VIDEO_AUDIO=/tmp/demo_audio ACRE_DEMO_PASSWORD=... python3 demo/record.py /tmp/take_p
python3 demo/splice.py /tmp/take /tmp/take_p /tmp/take_s preview   # then assemble /tmp/take_s
ACRE_VIDEO_AUDIO=/tmp/demo_audio python3 demo/assemble.py /tmp/take /tmp/out acre-ai-demo main
ACRE_VIDEO_AUDIO=/tmp/demo_audio python3 demo/assemble.py /tmp/take /tmp/out acre-ai-demo-deep-dive deep
python3 demo/storyboard.py /tmp/out/acre-ai-demo_edit.json /tmp/out/acre-ai-demo-deep-dive_edit.json ../../docs/video/acre-ai-demo/storyboard.md
```
