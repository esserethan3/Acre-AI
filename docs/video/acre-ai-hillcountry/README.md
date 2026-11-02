# Acre AI: land for Hill Country subdivisions, eight tracts measured (2026-10-13)

A film for the land-development companies that build subdivisions in the Hill Country and the
counties west and north of Austin: off a county road or a ranch road, on wells and a co-op line,
often an hour from a city. Eight tracts of 500 acres or more, one in each of eight counties, each
shown as what it is: where it lies, how big it is, who serves it, what the flood map and the
ground allow, the road in, and what remains to verify. A chapter then explains what the county
clerks' official public records add once Acre holds them: the chain of title, deeds of trust,
easements, mineral and groundwater reservations, plats, and the leads that come from recent
filings.

No score, rank, grade or model name appears in the film. The film names no developer and is
written to be sent to any of them. Nothing about slope, views or population growth is said;
where the ground is steep the film says so in acres.

Every capability shown is a real interaction with the running portal, recorded live at
2560×1440 (18:53). The film carries burned-in captions, a soft caption track and MP4
chapters, one per tract.

| File | What it is |
|---|---|
| `storyboard.md` | The narration line by line, with film timestamps, and the portal action and result behind each shot |
| `evidence-note.md` | How the eight were chosen (the per-county calls), the figures behind every card, sources and dates, what the film does not claim |
| `../acre-ai-hillcountry.srt`, `.vtt` | The captions |

The MP4 is build output and stays out of git: one master at 2560×1440 and a smaller copy
made from it for review.

## The chapters

| # | Chapter | Nearest town · road | What the chapter shows |
|---|---|---|---|
| — | The screen (0:00) | — | Title card; what was screened (92,026 tracts in 252 counties, read out by county) and what "suitable" means |
| 1 | Blanco County · 839 acres (1:10) | Marble Falls 5.3 mi · RM 962 | unincorporated, no zoning; wells and a co-op line; outside the floodplain; RM 962 frontage |
| 2 | Llano County · 1,400 acres (2:56) | Granite Shoals 3.0 mi · Lula Haywood | unincorporated, no zoning; 434 wells within two miles; 8% in the floodplain; Lula Haywood county road, SH 71 |
| 3 | Lampasas County · 3,441 acres (4:39) | Lampasas 3.5 mi · FM 580 | unincorporated, no zoning; 3,441 acres; Corix water certificate; outside the floodplain; FM 580 frontage, US 183 |
| 4 | Mills County · 939 acres (6:49) | Lampasas 25.4 mi · County Road 427 | unincorporated, no zoning; Corix water certificate; outside the floodplain; County Road 427 frontage, US 183 |
| 5 | Gillespie County · 575 acres (8:48) | Fredericksburg 4.0 mi · Feller-Hahn Rd | unincorporated, no zoning; 153 wells within two miles; outside the floodplain; Feller-Hahn Road frontage, US 87 |
| 6 | Kendall County · 585 acres (10:34) | Boerne 9.7 mi · RM 474 | unincorporated, no zoning; wells and a co-op line; 4% in the floodplain; RM 474 frontage, SH 46 |
| 7 | Kerr County · 511 acres (12:19) | Kerrville 0.7 mi · County Road 918 | Kerrville ETJ; City of Kerrville water certificate; outside the floodplain; county-road frontage, SH 16 |
| 8 | Bandera County · 627 acres (14:20) | San Antonio 13.5 mi · English Crossing Rd | unincorporated, no zoning; Bandera Electric; 192 wells within two miles; 2% in the floodplain; English Crossing Road frontage, SH 16 |
| — | What the clerk's records will add (16:08) | — | The records card; the labelled sample instrument set on the documents desk; the Analysis flag (minerals reserved in a 1974 deed); the runsheet; where the records campaign stands |
| — | Eight tracts, side by side (17:51) | — | The end card: the table, what to verify on every tract, the data credits |

Each tract's chapter follows the same five shots: the fact card; the land-records map with
the district's outline in its survey and the Railroad Commission's wells, laterals and
pipelines; the aerial; the parcel geometry measured on the outline (floodplain, floodway,
grade, easements, net developable acres, frontage); and the water desk (service areas,
wells, aquifer and district).

## How the tracts were chosen

The portal's own ask, "Hill Country, 500 acres or larger, develop and sell lots, show me the
best", run on the film date, plus the same ask for Lampasas and Mills counties; one more gate
by hand, no oil or gas well on the tract (a pipeline crossing was allowed); then the first
tract in the screen's order in each county that measured clean. The calls in each county,
and the tracts passed over, are in `evidence-note.md`. Burnet County's tracts are not loaded
(its StratMap pull is skipped by `large_tracts.py`), so it could not be screened; the scope
card says so.

## How it was made

- **Facts:** `platform/video/showcase/build_facts.py` reads each tract's site payload, its
  geometry measured on the outline, its records overview and its water desk from the running
  portal and writes `platform/video/hillcountry/properties.json`. The cards, the end table and
  the evidence note are built from that file; no figure is typed by hand.
- **Frontage:** for this film the geometry's frontage check reads the road pass's TxDOT Roadway
  Inventory cache (county roads and local streets, with their names), so the cards can say
  "1,318 ft of boundary beside County Road 427" where before only the state system was
  measured. Lampasas and Mills were run through the road pass first.
- **Narration:** `platform/video/hillcountry/narrate.py` writes the scenes into
  `narration.json` from `properties.json`, spelling numbers and road names out for the voice
  (`platform/video/tts.py`, Kokoro `af_heart`).
- **Recorder:** `platform/video/showcase/record.py` with `ACRE_FILM_DIR` pointing at the film
  folder, driving headless Chromium through the shared `platform/video/rec.py`. The portal
  prints the strategy score in the site hero and in the land-records header; the recorder keeps
  the hero out of view and removes the score fragment from the records header before each
  records shot, including after every tab change in the records chapter. The title card says
  so. Nothing else in the portal is changed.
- **Records chapter:** no county's deed index is loaded, so the documents desk runs on the
  portal's labelled sample set (fictitious, watermarked, attached to one real Midland section).
  The status card's counts come from `records_requests/deeds/clerk_replies_tracker.csv` on the
  film date; the rule is in the evidence note.
- **Assembly:** `platform/video/demo/assemble.py` with `ACRE_VIDEO_NARRATION` pointing at the
  film's narration; the caption band carries the chapter and "LIVE · ACRE INDEX · PUBLIC DATA".
- **Speed:** recorded at half speed and played at double speed; the title card says so.
- **Storyboard and evidence note:** `storyboard.py` and `evidence.py` in `platform/video/showcase`,
  run with `ACRE_FILM_DIR` set to the film folder.

## Reproduce

```sh
ACRE_DEMO_PASSWORD=... ACRE_PORTAL_DB=/tmp/v/portal.sqlite ACRE_REPORTS=/tmp/v/reports \
  ACRE_DOCS=/tmp/v/docs ACRE_REQUEST_FILES=/tmp/v/req python3 platform/portal/app.py --port 8320 &
python3 platform/bulk/roads_bulk.py --county Lampasas && python3 platform/bulk/roads_bulk.py --county Mills
python3 platform/bulk/build_index.py --county Lampasas --strategy-scores --redo   # and Mills
cd platform/video
export ACRE_FILM_DIR=$PWD/hillcountry
python3 showcase/build_facts.py                      # hillcountry/properties.json from the portal
python3 hillcountry/narrate.py                       # the scenes into hillcountry/narration.json
python3 tts.py hillcountry/narration.json /tmp/hc_audio <kokoro model dir>
ACRE_VIDEO_AUDIO=/tmp/hc_audio ACRE_DEMO_PASSWORD=... python3 showcase/record.py /tmp/hc_take
ACRE_VIDEO_NARRATION=hillcountry/narration.json ACRE_VIDEO_AUDIO=/tmp/hc_audio python3 demo/assemble.py /tmp/hc_take /tmp/hc_out acre-ai-hillcountry main
python3 showcase/storyboard.py /tmp/hc_out/acre-ai-hillcountry_edit.json ../../docs/video/acre-ai-hillcountry/storyboard.md
python3 showcase/evidence.py ../../docs/video/acre-ai-hillcountry/evidence-note.md
```
