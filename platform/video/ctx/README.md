# Central Texas developer demonstration: how the films are made

Two films, recorded live from the portal in its developer presentation mode (`ACRE_PRESENTATION=developer`,
`platform/portal/present.py`): no score, readiness, weight, rank, tier, grade or recommendation reaches a screen, a memo or
an export, and oil, gas and mineral subjects are left out. Groundwater, water supply and surface, drainage and electric
easements stay in. Unset the variable and restart, and the portal is as it was.

| File | Does |
|---|---|
| `selection.json` | The rule the seven tracts were chosen by (2,500 acres or more by the roll or the tract's own outline; facts only, no score read), why each one, and why each of the other eleven counties has none |
| `build_narration.py` | Writes both narration files from the running portal: every figure a caption states is read from the portal's own responses in the presentation mode |
| `narration.json` | The full film, scene by scene: `cap` is the caption, `say` what the voice reads |
| `narration_short.json` | The short film |
| `record.py` | Drives the portal in headless Chromium at 1600×810 CSS px × 1.2 (1920×972 device px) and captures frames through the CDP screencast; every action is a real interaction, each narration line starts when the choreography reaches it (`../rec.py`) |
| `assemble.py` | The demonstration film's assembler at 1920×1080: the portal frame over a 108 px band for the captions and the chapter; MP4 (H.264 + AAC) with burned-in captions, a soft caption track and MP4 chapters, plus `.srt`, `.vtt` and the chapter list |
| `transcript.py` | The transcript of a rendered film: chapters with start times, then every line with its time |
| `deliverables.py` | The written deliverables, read from the running portal: the county coverage table, each tract's fact memo, the exports, the source ledger and an exclusion check of every file |

## Reproduce

```sh
# 1. the portal in the presentation mode, on a scratch database (never the production store)
ACRE_PRESENTATION=developer ACRE_PORTAL_DB=/tmp/ctx/portal.sqlite ACRE_REPORTS=/tmp/ctx/reports \
  python3 platform/portal/app.py --port 8320 --no-bootstrap &

# 2. the demonstration project (the seven tracts in selection.json) — once, through the API:
#    POST /api/projects {"name": "Central Texas subdivision demonstration", ...}
#    POST /api/projects/<id>/sites {"sites": [{"county": ..., "apn": ...}, ...]}
#    POST /api/searches {"text": <the film's search sentence>, "project_id": <id>, "monitor": true}, then POST /api/searches/<sid>/run
#    POST /api/reports {"county": ..., "apn": ...} for each tract (the fact memos the workspace lists)

# 3. the narration, read from the running portal, then the voice (Kokoro, voice af_heart; the model files kokoro-v1.0.onnx and voices-v1.0.bin)
ACRE_DEMO_PASSWORD=... python3 platform/video/ctx/build_narration.py --project <id>
python3 platform/video/tts.py platform/video/ctx/narration.json /tmp/ctx/audio <kokoro model dir>
python3 platform/video/tts.py platform/video/ctx/narration_short.json /tmp/ctx/audio_short <kokoro model dir>

# 4. record and assemble (ACRE_SLOW=2.0: recorded at half speed, played at double)
ACRE_VIDEO_AUDIO=/tmp/ctx/audio ACRE_DEMO_PASSWORD=... python3 platform/video/ctx/record.py /tmp/ctx/take main
ACRE_VIDEO_AUDIO=/tmp/ctx/audio ACRE_VIDEO_NARRATION=platform/video/ctx/narration.json \
  python3 platform/video/ctx/assemble.py /tmp/ctx/take /tmp/ctx/out acre-ai-central-texas main
ACRE_VIDEO_AUDIO=/tmp/ctx/audio_short ACRE_DEMO_PASSWORD=... python3 platform/video/ctx/record.py /tmp/ctx/take_short short
ACRE_VIDEO_AUDIO=/tmp/ctx/audio_short ACRE_VIDEO_NARRATION=platform/video/ctx/narration_short.json \
  python3 platform/video/ctx/assemble.py /tmp/ctx/take_short /tmp/ctx/out acre-ai-central-texas-short short

python3 platform/video/ctx/transcript.py /tmp/ctx/out acre-ai-central-texas platform/video/ctx/narration.json
python3 platform/video/ctx/transcript.py /tmp/ctx/out acre-ai-central-texas-short platform/video/ctx/narration_short.json

# 5. the written deliverables
ACRE_DEMO_PASSWORD=... python3 platform/video/ctx/deliverables.py /tmp/ctx/deliverables --project <id> --film /tmp/ctx/out
```

Audio, takes and the rendered films are build output and stay out of git.

The full film saves one draft verification request (Lampasas, a will-serve request to the water service area's holder) and one fact memo on camera.
Before a second take, delete those two rows from the scratch database so the screens show the same state; nothing is
sent either way. A line that opens a new page waits until the line before it has been spoken, so a screen never changes
under a sentence about the previous one.

## What the films do not claim

The tracts are examples chosen by facts, not recommendations. A tract's page is a screen of public layers measured on the
appraisal district's drawn outline: not a survey, a wetland delineation, a flood study, a title search or a feasibility
finding. Water service areas are not commitments to serve. Lot counts are arithmetic on net acres, not a lot layout, and carry no
price: the development allowances' dollar ranges and asking-price bands are left off the property screens, the memos and
the narration. The county records statement describes work in progress.
