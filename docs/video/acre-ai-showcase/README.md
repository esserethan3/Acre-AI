# Acre AI showcase: the best large tracts for development in Texas (2026-10-13)

A film for land-development companies and their acquisition teams that shows properties,
not scores. Eight tracts of 500 acres or more, one for each of eight markets, each shown
as what it is: where it lies, how big it is, who serves it, what the flood map and the
ground allow, what the access looks like, and what remains to verify.

No score, rank, grade or model name appears in the film. Acre's screen chose the order
of consideration (see the evidence note); the film presents the tracts in a geographic
order and states only measured facts.

Every capability shown is a real interaction with the running portal, recorded live at
2560×1440 (12:17). The film carries burned-in captions, a soft caption track and MP4
chapters, one per tract.

| File | What it is |
|---|---|
| `storyboard.md` | The narration line by line, with film timestamps, and the portal action and result behind each shot |
| `evidence-note.md` | How the eight were chosen (and the two judgment calls), the figures behind every card, sources and dates, what the film does not claim |
| `../acre-ai-showcase.srt`, `.vtt` | The captions |

The MP4 is build output and stays out of git: one master at 2560×1440 and a smaller copy
made from it for review.

## The eight tracts

| # | Chapter | Market | What the chapter shows |
|---|---|---|---|
| — | The screen (0:00) | — | Title card; what was screened (92,026 tracts in 252 counties) and what "suitable" means |
| 1 | Denton County · 551 acres (0:55) | Fort Worth, north | Inside the city limits; City of Fort Worth water; outside the floodplain; Barnett Shale ground with 18 wells on the tract |
| 2 | Tarrant County · 689 acres (2:20) | Fort Worth | Inside the city limits; City of Fort Worth water (57%); 4% floodplain; 15 wells on the tract; frontage on a mapped road |
| 3 | Ellis County · 749 acres (3:41) | Dallas, south | Inside Red Oak; Rockett SUD water; 1% floodplain; no pipelines |
| 4 | Hunt County · 872 acres (4:54) | Dallas, east | Unincorporated, no zoning; Caddo Basin SUD water; Greenville sewer; 2% floodplain |
| 5 | Bexar County · 892 acres (6:10) | San Antonio | Inside the city limits; SAWS water and sewer; 6% floodplain |
| 6 | Travis County · 1,012 acres (7:20) | Austin | Inside Austin's ETJ; Creedmoor-Maha water; Austin sewer; 9% floodplain; SH 45 frontage |
| 7 | Comal County · 1,515 acres (8:39) | Hill Country | Unincorporated; SJWTX water; no sewer certificate; 6% floodplain; SH 46 frontage |
| 8 | Chambers County · 1,017 acres (10:13) | Houston, east | Inside Baytown's ETJ; Baytown Area Water Authority water; Gulf Coast Authority sewer; outside the floodplain |
| — | Eight tracts, side by side (11:31) | — | The end card: the table, what to verify on every tract, the data credits |

Each tract's chapter follows the same five shots: the fact card; the land-records map with
the district's outline in its survey and the Railroad Commission's wells, laterals and pipelines; the aerial;
the parcel geometry measured on the outline (floodplain, floodway, grade, easements, net
developable acres, frontage); and the water desk (service areas, wells).

## How it was made

- **Facts:** `platform/video/showcase/build_facts.py` reads each tract's site payload,
  its geometry measured on the outline and its water desk from the running portal and
  writes `properties.json`. The cards, the end table and the evidence note are built from
  that file; no figure is typed by hand.
- **Recorder:** `platform/video/showcase/record.py` drives headless Chromium against the
  portal through the shared `platform/video/rec.py`. The portal prints the strategy score
  in the site hero and in the land-records header. The recorder keeps the hero out of
  view, and removes the score fragment from the records header before each records shot
  (the overview page is too short to scroll it away). The title card says so. Nothing
  else in the portal is changed.
- **Narration:** `platform/video/showcase/narration.json`, voiced by `platform/video/tts.py`
  (Kokoro, `af_heart`).
- **Assembly:** `platform/video/demo/assemble.py` with `ACRE_VIDEO_NARRATION` pointing at
  the showcase narration; the caption band carries the chapter and "LIVE · ACRE INDEX ·
  PUBLIC DATA".
- **Speed:** recorded at half speed and played at double speed; the title card says so.
- **Storyboard and evidence note:** `storyboard.py` and `evidence.py` in the same folder.

## Reproduce

```sh
ACRE_DEMO_PASSWORD=... ACRE_PORTAL_DB=/tmp/v/portal.sqlite ACRE_REPORTS=/tmp/v/reports \
  ACRE_DOCS=/tmp/v/docs ACRE_REQUEST_FILES=/tmp/v/req python3 platform/portal/app.py --port 8320 &
cd platform/video
python3 showcase/build_facts.py                      # properties.json from the portal
python3 tts.py showcase/narration.json /tmp/sc_audio <kokoro model dir>
ACRE_VIDEO_AUDIO=/tmp/sc_audio ACRE_DEMO_PASSWORD=... python3 showcase/record.py /tmp/sc_take
ACRE_VIDEO_NARRATION=showcase/narration.json ACRE_VIDEO_AUDIO=/tmp/sc_audio python3 demo/assemble.py /tmp/sc_take /tmp/sc_out acre-ai-showcase main
python3 showcase/storyboard.py /tmp/sc_out/acre-ai-showcase_edit.json ../../docs/video/acre-ai-showcase/storyboard.md
python3 showcase/evidence.py ../../docs/video/acre-ai-showcase/evidence-note.md
```
