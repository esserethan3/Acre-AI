# Developer demonstration: water, infrastructure, subdivision feasibility and county clerk records

One Burnet County ranch (appraisal account B0713-0000-00103-000) taken through the developer's question: what could be
built, what evidence supports it, what could constrain it, and what must be resolved before buying or committing to
engineering. Four Hill Country tracts are set beside it in the compare view, and a separate Martin County tract shows how
recorded documents enter the decision where the clerk's records are in hand. No score, rank or asking price appears.

The film mixes three kinds of picture, and labels each on screen:

* **portal screens**, captured from the running portal in developer presentation mode (`ACRE_PRESENTATION=developer`),
  with the marks (`shots.json`) located on the page at capture time, so a highlight sits on the words it explains;
* **documents**, cut from their own sources (`docs.json`): rule books from the publishers' PDFs, the state well report as
  TWDB's viewer serves it, and recorded scans as the Martin County clerk's vendor delivered them, with private names,
  signatures and amounts covered in the picture itself. The names themselves are kept out of git, in
  `cad_local/devdemo_covers.json` (the scans' cover phrases, and the names the records desk's needs-a-look lines can
  carry); `docs.py` and the reader captures in `capture.js` refuse to run without it;
* **drawings** made from the same data the portal reads (`visuals.py`): the screen map, the access map, the well map, the
  yield, depth and water-level charts, the region and the Texas coverage map.

The records "pattern" panels in chapter 4 (finding, document, passage, basis for the link, what it means, still open) are
the film's own summary of the instruments just shown, and say so; they are not a portal screen.

| File | Does |
|---|---|
| `shots.json`, `capture.js` | The portal screens: route, actions, the card or selector to capture, and the marks (text located inside the card at capture time, in 2× pixels). `capture.js` logs in, captures each shot and writes `shots.meta.json`; `--only=` re-takes some and keeps the rest. |
| `docs.json`, `docs.py` | The document crops: page, clip, the phrases to highlight (found by their own words; a phrase not found is an error) and the covers. Writes the crops and `docs.meta.json`. |
| `visuals.py` | The drawings, as SVG with `data-k` cues so each layer arrives with its line. |
| `film.py` | The scenes and the narration from one fact set: it reads the saved portal payloads and asserts every figure the narration states (`facts.json`), cuts the captures, and writes `film.json`, `narration.json` and `facts.json`. |
| `stage.html`, `stage.js` | The stage: `seek(scene, t, cues, T, durs)` draws a scene at an exact time (panes with moving cameras and highlights, cards, drawings, the 3D flyover from the earlier film). A new drawing waits for its rasters before the frame is taken. |
| `voice.py` | Kokoro (`af_heart`), one wav a line; a line whose spoken text is unchanged keeps its audio. |
| `timeline.py` | Lays the lines on the clock from the voice's durations: a lead, a gap between lines, a tail. |
| `share/share.py` | The copy to send (CRF 24, a keyframe in every pause between spoken lines) and, cut from it without encoding again, the parts for the player page: each part under 13.5 MB, each opening on a pause. |
| `share/build_page.py`, `share/page.template.html` | The player page: the parts played as one film (two video elements take turns; one seek bar with the chapters marked), the chapters and the transcript, a `#chapter-N` link that starts at a chapter. A server that will not answer byte ranges gets the part fetched whole. |

The recorder (`../hcranch/record.js`), the assembler (`../ctx/assemble.py`, 1920×1080 with the caption band, soft
captions and MP4 chapters) and the transcript (`../ctx/transcript.py`) are shared with the earlier films. The recorder
captures device pixels (Playwright's screenshot: 1920×972 for the 1600×810 stage at 1.2) and stops if a probe frame comes
out any other size; CDP's own capture call returned the CSS size here, which the assembler would have scaled up.

## Reproduce

```sh
S=<scratch dir>; export ACRE_PRESENTATION=developer
# the portal on 127.0.0.1:8320 in presentation mode, a demo login in $S/portal/.pw
ACRE_DOCS_META=$S/docs/docs.meta.json ACRE_DEMO_PASSWORD_FILE=$S/portal/.pw NODE_PATH=<global node_modules> \
  node capture.js http://127.0.0.1:8320 shots.json $S/shots
python3 docs.py <rules dir> <sdr dir> $S/docs
ACRE_DD_SHOTS=$S/shots ACRE_DD_DOCS=$S/docs ACRE_DD_API=$S/api ACRE_DD_HC=<hcranch build>/film/data/Burnet__B0713-0000-00103-000 \
  ACRE_DD_MEMO=$S/memo/burnet_memo.pdf ACRE_DD_STAGE_ASSETS=<hcranch build>/film python3 film.py $S/build
python3 voice.py $S/build/narration.json $S/audio <kokoro model dir>
python3 timeline.py $S/build/narration.json $S/audio $S/build/film.json $S/take
python3 -m http.server 8765 --bind 127.0.0.1 --directory $S/build &
node ../hcranch/record.js http://127.0.0.1:8765/stage.html $S/take/timeline.json $S/take
ACRE_VIDEO_AUDIO=$S/audio ACRE_VIDEO_NARRATION=$S/build/narration.json python3 ../ctx/assemble.py $S/take $S/out acre-ai-developer-demonstration main
python3 ../ctx/transcript.py $S/out acre-ai-developer-demonstration $S/build/narration.json
python3 share/share.py $S/out acre-ai-developer-demonstration $S/out/narration.wav $S/share
python3 share/build_page.py $S/share $S/out --poster $S/take 40
# publish $S/share/index.html as an Artifact with poster.jpg and v/p*.mp4 as its files (15 MB a file, 64 MB a publish)
```

`$S/api` holds the portal payloads the film reads (the Burnet site and water desk, the geometry and encumbrances, the
Martin documents list and archive links), saved from the running portal on the day of recording; `film.py` asserts the
figures it narrates against them, so a changed payload stops the build instead of reaching the voice. Two recorders can
split the scenes (`--only`, `--prefix`, `--json`) and their frame lists are merged by time before assembling.
