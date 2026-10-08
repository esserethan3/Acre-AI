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
python3 assemble.py take out acre-ai-burnet-developer-walkthrough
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
