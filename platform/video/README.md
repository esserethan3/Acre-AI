# Burnet developer walkthrough: how the video is made

The film is recorded from the running portal, not mocked. Every number on
screen comes from the portal as it stood at recording time.

| File | Does |
|---|---|
| `narration.json` | The script, scene by scene. `cap` is the caption; `say` is what the voice reads (parcel IDs digit by digit, numbers in words). |
| `tts.py` | Renders each line to `audio/<scene>_<i>.wav` and writes `audio/durations.json` (Kokoro, voice `af_heart`). |
| `record.py` | Drives the portal in headless Chromium at 1920×1080 device pixels and captures frames through the CDP screencast. Each scene's actions wait on the narration line they illustrate. It records at half speed and plays back at double speed, for smooth motion. |
| `assemble.py` | Puts the frames and the narration on one clock. Writes the MP4 (H.264 + AAC, burned-in captions plus a soft caption track) and the `.srt` and `.vtt` captions. |

```sh
# a portal with the Burnet index built with --strategy-scores, on a scratch database
ACRE_DEMO_PASSWORD=... ACRE_PORTAL_DB=/tmp/v/portal.sqlite ACRE_REPORTS=/tmp/v/reports \
  python3 platform/portal/app.py --port 8320 &
cd platform/video
python3 tts.py narration.json audio <kokoro model dir>   # kokoro-v1.0.onnx + voices-v1.0.bin
ACRE_DEMO_PASSWORD=... python3 record.py take
python3 assemble.py take out <film name>      # the Burnet walkthrough was purged with the Regrid data (2026-10-09)
```

`audio/`, `take*/` and `out/` are build output and stay out of git.

## The statewide film (2026-10-08)

`statewide/` holds the second film: a statewide search, then the Hill Country,
with three examples (Travis 0456180304, Comal 780802000100, Comal 740151001800).
It uses the same `tts.py` and `assemble.py`; its recorder reads the narration
next to it and the audio from `ACRE_VIDEO_AUDIO`.

```sh
python3 tts.py statewide/narration.json /tmp/sw_audio <kokoro model dir>
ACRE_VIDEO_AUDIO=/tmp/sw_audio ACRE_DEMO_PASSWORD=... python3 statewide/record.py take
ACRE_VIDEO_AUDIO=/tmp/sw_audio python3 assemble.py take out acre-ai-texas-hill-country-walkthrough
```

## The land records film (2026-10-08)

`landrecords/` keeps the statewide film's scenes and adds numbered sections
(13 in all, Water among them) in the style of the land-desk design mockup. Each section opens on a
lower-third title with a red rule, and a corner tag says what is on screen:
live public data, live RRC permits, or the sample instrument set. The film is
recorded in the portal's dark theme.

The sections, after the statewide and Hill Country scenes:

- Land: Travis A-218 and the 1,012-acre tract.
- Water: the Comal ranch tract's water wells, what drillers found there, and
  its water availability.
- Advanced search, the matched tract, parcel documents, preview and machine
  reading, analysis, pay zones and wells, and the runsheet: all on Midland
  Section 13, Block 41 T1S, A-334.

See `docs/land-records-desk-2026-10-08.md`.

```sh
python3 platform/portal/landrecords.py warm --county Midland --apn 00004110.013.1000 --radius-mi 2   # RRC permits, ~1.2 s a request
python3 tts.py landrecords/narration.json /tmp/lr_audio <kokoro model dir>
ACRE_VIDEO_AUDIO=/tmp/lr_audio ACRE_DEMO_PASSWORD=... python3 landrecords/record.py take
ACRE_VIDEO_AUDIO=/tmp/lr_audio python3 assemble.py take out acre-ai-land-records-walkthrough
```

## The product demonstration (2026-10-08)

`demo/` is the demonstration for land-development teams: one Texas land search,
followed from the question to the acquisition hand-off, in eight chapters, with a
separate deep dive on Railroad Commission wells and pay zones. It records at
2560×1440 (1707×860 CSS px at 1.5×). The assembler adds a 150 px band under the portal
frame for the captions, the chapter and the data status ("LIVE …" or "SAMPLE
INSTRUMENTS · FICTITIOUS PARTIES"), so captions never cover the screen.

Each narration line starts when the choreography reaches it, so a slow response
becomes a pause instead of a voice describing a screen that has not arrived. The
preview is recorded last and assembled first.

Files the film downloads (the memo PDF and the runsheet Excel) are opened in a plain
viewer page built from the downloaded file itself.

The storyboard, the feature coverage, the evidence note and the exports are in
`docs/video/acre-ai-demo/`.

```sh
python3 tts.py demo/narration.json /tmp/demo_audio <kokoro model dir>
ACRE_VIDEO_AUDIO=/tmp/demo_audio ACRE_DEMO_PASSWORD=... python3 demo/record.py /tmp/take          # a fresh demo workspace
ACRE_VIDEO_AUDIO=/tmp/demo_audio python3 demo/assemble.py /tmp/take /tmp/out acre-ai-demo main
ACRE_VIDEO_AUDIO=/tmp/demo_audio python3 demo/assemble.py /tmp/take /tmp/out acre-ai-demo-deep-dive deep
```
