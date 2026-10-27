# Hill Country ranches: how the film is made

Five Hill Country ranches of 2,000 acres or more, each with a named creek through it, real relief, ground to
build on, strong water wells nearby and a transmission line close by. The film shows the land, the water, the
grid, and the drillers' own logs, with no score, rank or price on any screen.

Unlike the portal walkthroughs, this film is drawn, not screen-recorded. A purpose-built stage page draws every
scene at an exact time from the same public sources the portal reads, and each frame is captured. The look is the
films' own: IBM Plex, the dark ground, the amber rule, the lower-third chapter titles. The captions band, the
chapters, the voice and the stereo send copy come from the Central Texas film's assembler (`../ctx/assemble.py`).

| File | Does |
|---|---|
| `screen.py` | Measures every tract of 2,000 acres or more in the portal's sixteen Hill Country counties on its own outline. It reads the drillers' reports within 2 and 5 miles (yield, test, level, depth), the NHD creeks inside it, 3DEP relief and grade, FEMA floodplain, PAD-US protected land, HIFLD lines and substations, the EIA-861 territory and TxDOT frontage. |
| `prep.py` | Builds one property's assets: the 10 m terrain, the NAIP aerial, the ground classes, the wide hillshade, and the three drillers' logs shown on screen. |
| `film.py` | Writes the stage's scene file (`film.json`) and the narration (`narration.json`) from the same numbers, plus `selection.json`, the rule and the counts. It also copies the stage page beside the data. |
| `stage.html`, `stage.js` | The stage. `seek(scene, t, cues, T, durs)` draws a scene at time `t` (three.js r128 for the terrain, 2D canvas for the maps). It returns a signature, so a frame identical to the last is not captured again. |
| `timeline.py` | Lays each line on the clock from the measured voice durations: a lead, a gap between lines, and a tail. A few lines wait a little longer for a picture to settle. |
| `record.js` | Drives the stage in headless Chromium at 1600×810 CSS px × 1.2 (1920×972) and writes `frames/` and `frames.json`. `--only`, `--prefix` and `--json` let two recorders split the scenes. `--at scene:t,...` writes test frames. |
| `selection.json`, `narration.json` | The rule, the counts and the five tracts; the script as spoken. |

## The rule

All of it is facts. A tract counts at 2,000 acres or more: the roll's legal acreage, or the drawn outline where the
roll records none. It must also pass each of the following, all measured on its own outline:

- not public land or under a conservation easement over a tenth of it (PAD-US 4.1);
- a named creek or river half a mile or more inside it (USGS NHD);
- 200 ft or more of relief (USGS 3DEP 10 m, 0.5th to 99.5th percentile);
- 1,000 acres or more under 15% grade, outside FEMA's 1% floodplain;
- a supply well within 2 miles whose driller reported 35 gpm or more, and ten such reports within 5 miles (TWDB SDR);
- a transmission line within 2 miles (HIFLD).

One tract per county is kept: the one with the most 35 gpm reports within 2 miles. The five counties where that
count is highest are in the film. In the 2026-10-27 screen, 59 tracts went in and 14 passed every step. The other
nine are listed on the side-by-side screen.

## Reproduce

```sh
export ACRE_HC_BUILD=cad_local/hcranch          # build output, gitignored
python3 platform/video/hcranch/screen.py --workers 4
python3 platform/video/hcranch/prep.py $ACRE_HC_BUILD/film/data "Burnet:B0713-0000-00103-000" "Blanco:26870000001323001" \
    "Gillespie:A0511-0023-000000-00" "Hays:10-0368-0003-00000-8" "Real:A0-53-11-00002"
python3 platform/video/hcranch/film.py
python3 platform/video/tts.py $ACRE_HC_BUILD/film/narration.json $ACRE_HC_BUILD/audio <kokoro model dir>
python3 platform/video/hcranch/timeline.py $ACRE_HC_BUILD/film/narration.json $ACRE_HC_BUILD/audio $ACRE_HC_BUILD/film/film.json $ACRE_HC_BUILD/take
python3 -m http.server 8765 --bind 127.0.0.1 --directory $ACRE_HC_BUILD/film &
node platform/video/hcranch/record.js http://127.0.0.1:8765/stage.html $ACRE_HC_BUILD/take/timeline.json $ACRE_HC_BUILD/take
ACRE_VIDEO_AUDIO=$ACRE_HC_BUILD/audio ACRE_VIDEO_NARRATION=$ACRE_HC_BUILD/film/narration.json \
  python3 platform/video/ctx/assemble.py $ACRE_HC_BUILD/take $ACRE_HC_BUILD/out acre-ai-hill-country-ranches main
python3 platform/video/ctx/transcript.py $ACRE_HC_BUILD/out acre-ai-hill-country-ranches $ACRE_HC_BUILD/film/narration.json
# the copy to send to a phone: the share copy re-encoded (415 MB at CRF 18 -> 116 MB at CRF 24, still 1080p, stereo)
ffmpeg -i $ACRE_HC_BUILD/out/acre-ai-hill-country-ranches-share.mp4 -map 0:v:0 -map 0:a:0 -c:v libx264 -preset medium -crf 24 \
  -pix_fmt yuv420p -c:a aac -b:a 128k -ac 2 -movflags +faststart $ACRE_HC_BUILD/out/acre-ai-hill-country-ranches-send.mp4
```

Two recorders can split the scenes (`--only`, `--prefix a|b`, `--json frames_a.json|frames_b.json`); merge the two
frame lists by time into `frames.json` before assembling. The 2026-10-27 take: 8,126 frames in about 33 minutes on
4 cores, the 3D flyovers about a second a frame in SwiftShader; a still picture is drawn once and held.

The screen asks public services live: TxGIO parcels, TWDB WellReports, USGS NHD and 3DEP, FEMA NFHL, PAD-US,
HIFLD and TxDOT. The yields, levels and logs come from `data/water/sdr_tech/` (the TWDB SDR full download,
committed).

## What it reads, and what it never does

- **Owner names.** No owner name, owner address or mailing address is stored or shown. The outline service returns
  them, and `outline.py` keeps none. The TWDB well services are never asked for them.
- **Public owners.** Before the film, the owner field of the 14 survivors was checked for public or institutional
  keywords without keeping the names. None matched.
- **Yields.** A yield is what one well gave on its test day, most often jetted while drilling. Every figure on
  screen carries its test and its form ("at least", a range). One report, a domestic well "jetted at 4,030 gpm"
  near the Burnet tract, is plainly a recording error. The film states no 5-mile maximum, and the logs are chosen
  within 2 miles first. A report whose yield and water level are the same number is left out of the logs.
- **Use of each well.** The counts are of supply wells (domestic, irrigation, stock, public supply, industrial) plus
  the reports whose use the WellReports query did not return. That query's box reaches about 4.8 miles east and
  west of a tract, so a few reports near the 5-mile edge come back without a use. In the 2026-10-27 screen that is
  121 of the 12,069 reports, about 1%.
- **Electric service.** The EIA-861 territories overlap at county scale. Where more than one cooperative reports
  territory, the film names them all and says the certificate holder confirms service. Distribution lines are not
  on any public map.
- **What the film does not claim.** It is not a listing, a price, a survey, a title search, a flood study or legal
  access, and nothing in it says a ranch is for sale.

Audio, takes, frames and the rendered films are build output and stay out of git.
