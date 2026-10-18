# Acre AI: land for subdivision in sixteen Central Texas counties (2026-10-18)

Two films for land developers who buy ground for large residential subdivisions and master-planned communities, recorded
live in the running portal on 18 October 2026 in its developer presentation mode. Everything on screen is a public record or
a measurement with its source. No score, readiness, weight, rank, tier, grade or recommendation from the scoring model
appears on a screen, in a memo, in an export or in the narration. Oil, gas, petroleum and mineral-rights subjects are left
out. Groundwater, water supply, and surface, drainage and electric easements stay in.

| Film | Length | Format | Chapters |
|---|---|---|---|
| `acre-ai-central-texas.mp4` (the full demonstration) | 31:45 | 1920×1080, 30 fps, H.264 + AAC; captions burned in and as a soft track | 12 |
| `acre-ai-central-texas-short.mp4` (the introduction for first contact; it points to the full film) | 3:41 | the same | 6 |

The MP4s are build output. They are delivered with this folder and are not committed. Portal responses play at twice
their real speed, and the opening card says so.

## The county records: all 254 counties, in progress

Both films make the point Ethan asked for in their first chapter and again at the close. The home screen's records card,
highlighted on camera, reads:

> Acre AI is acquiring the official public records of all 254 Texas counties, going back to sovereignty for each county.
> That work is under way: Martin County's archive is in the platform and being read now, and the county clerks are in the
> quoting stage. The counties in this demonstration are not in the records desk yet. When the acquisition is complete, the
> platform will carry up-to-date official records for every county.

- Full film: chapter 1, "County records" (0:39.7 to 1:22.6), and the close (31:30.8): "Sixteen counties today. All 254,
  from sovereignty, as the records arrive."
- Short film: chapter 1 (0:16.0 to 0:46.8) and the close (3:25.1).
- In the Kendall walkthrough (9:48), the land records desk opens the tract by its survey and abstract and says plainly that
  Kendall County's clerk records are not loaded yet.

## Files

| File | What it is |
|---|---|
| `../acre-ai-central-texas.srt`, `.vtt` | The full film's captions (258 cues) |
| `../acre-ai-central-texas-short.srt`, `.vtt` | The short film's captions (31 cues) |
| `transcript.md`, `transcript-short.md` | Every narration line as spoken, with its film time, under its chapter |
| `coverage.md`, `coverage.csv` | The county coverage table: all 16 counties, the index's inventory, the search's count, the tract followed, acreage on the roll and on the outline, net developable acres, water, jurisdiction, layers not measured, and where each county's example starts in each film |
| `checklist.md` | Features A to T: what is shown, in full or in part, where in each film, and what is missing |
| `sources.csv` | The source ledger: 33 publishers and layers behind the tract pages, with the date each store was built, its stated limitation, and the tracts it touches |
| `exclusion_check.txt` | Every word in every delivered file that names a score term or an excluded subject, with its context. It was read in full (see below) |
| `memos/<County>_<account>.md` | The fact memo for each of the 16 tracts, as the portal writes it in the presentation mode. The HTML and PDF versions, which carry the aerial, are delivered with the films |
| `exports/` | The exports the film shows: the project's 16 tracts and the search's 2,304 tracts as CSV and Excel, and the project as GeoJSON and KML. The search's GeoJSON and KML, at about 2 MB each, are delivered with the films |

The tooling and how to render the films again are in `platform/video/ctx/README.md`. The selection rule, and the reason
each tract was chosen, are in `platform/video/ctx/selection.json`.

## Chapters

### Full film (31:45)

| Starts | Chapter | What it shows |
|---|---|---|
| 0:00.0 | Acre AI · Central Texas | The title card: what the film is, how it was recorded, and what it leaves out |
| 0:39.7 | 1. County records | The records card on the home screen: all 254 counties back to sovereignty, in progress |
| 1:22.6 | 2. The region | The sixteen counties on the Census Bureau's boundaries, the index's large tracts in each, and each demonstration tract tested against the county lines |
| 2:18.9 | 3. Search | A sentence search; the chips it understood, two stated defaults, the 2,304 tracts that meet it by county with no ranking, and the export |
| 3:28.9 | 4. Walkthrough: Kendall County | One tract in full: identity and acreage, NAIP aerials and change, usable acreage, frontage, buildable ground, the evidence checklist, water and the water desk, wastewater, soils, hazards, power and internet, surroundings, market and values, lot arithmetic, development allowances, the entitlement timeline, the county's rules, the records desk, a draft letter to the groundwater district, the data room, and the fact memo |
| 11:00.9 | 5. Walkthrough: Lampasas County | The same page for a tract inside a public water service area, outside any city |
| 15:27.2 | 6. Walkthrough: Bell County | The same page in a city's extraterritorial jurisdiction, with transmission easements on the outline |
| 19:58.5 | 7. Every county | The other thirteen counties, one tract each: identity, the outline against the roll, net developable acres, water and frontage |
| 30:14.3 | 8. Compare, projects and monitoring | Three tracts side by side with no ranking; the sixteen in one project; the saved search with monitoring on |
| 30:46.5 | 9. Memos and exports | Every tract's memo in the workspace; the project's exports |
| 31:05.2 | 10. Limits | What it is, what is still open on every tract, and what it does not claim |
| 31:30.8 | Close | Sixteen counties today; all 254 as the records arrive |

### Short film (3:41)

| Starts | Chapter |
|---|---|
| 0:00.0 | Acre AI · Central Texas |
| 0:16.0 | 1. County records |
| 0:46.8 | 2. The region and the search |
| 1:19.7 | 3. One tract (Kendall County, Boerne's ETJ) |
| 2:45.9 | 4. Every county (Lampasas, Bell, Kerr and Burnet; compare; the project) |
| 3:25.1 | Close |

## The sixteen tracts

One tract in each county, chosen by facts and with no score read. Each county's 500-acre-and-larger tracts in the index were
screened so that the subjects the film leaves out are not on the tract, and each candidate was measured live on its own
outline. Of those that passed, the largest was kept, unless a smaller one showed a situation the larger does not: inside a
public water service area, or inside a city's extraterritorial jurisdiction. Kendall, Lampasas and Bell are the three deep
walkthroughs. Every tract's point lies inside the county its appraisal district names, tested against the Census Bureau's
county boundaries. The table, with acreage, water, jurisdiction and film times, is `coverage.md`.

The index holds each county's large tracts (500 acres and more) from the state's parcel layer. It is not a full county
parcel inventory, and the films say so. None of the tracts is said to be for sale, available, or represented by anyone.

## How the excluded subjects were kept out

**Presentation mode.** The portal runs with `ACRE_PRESENTATION=developer` (`platform/portal/present.py` and
`static/present.js`). It removes the scoring model's fields from every API response and draws the search, map, tract,
compare and project screens from facts. It also drops oil, gas and mineral fields and the sentences about them, and leaves
out blocks built for other kinds of project: industrial tax incentives, wholesale power prices, and the residual land
value. Unset the variable and restart, and the portal is as it was. No underlying record was changed.

**The exclusion check.** `exclusion_check.txt` lists all 385 matches in the 91 text, Excel and PDF files delivered, and
every one was read in context:
- **369 are disclaimers** that name what is left out ("no score, rank or recommendation", "oil, gas and mineral subjects
  are outside this memo").
- **16 are the timeline's `verdict` field** in each tract's raw `site.json`. It holds the entitlement timeline's estimate
  in months, not a score.

Both films were checked line by line. A frame from the middle of each of the full film's 180 narration lines and the short
film's 24 was compared with its caption, and the rendered MP4s were sampled for the burned-in captions.

## Production changes made for this demonstration

All of these are on branch `claude/real-estate-scoring-platform-ncahlg`:

- **Presentation mode** (`1d55a88f`, `51f7ad5e`, `d86e3e70`): fact-only search, tract page, compare, project, memo and
  exports; the regional map; the evidence checklist; the county records card.
- **Burnet's large tracts** loaded from the state collection (`86c5e72d`). The earlier demonstration notes reported Burnet
  missing; it now has 147 tracts of 500 acres or more in the index.
- **Wetlands** read from the USFWS National Wetlands Inventory map service where the local copy is absent. Wetlands,
  floodplain, slope and transmission corridors were measured on all 16 outlines, and no tract has a layer left unmeasured.
- **Today's fixes, found by reviewing the recorded frames** (`49eb0943`, `9335497b`, and this commit):
  - A line that moves the view now waits until the voice has finished the line before it. In the first takes, the screen
    ran up to one page ahead of the narration.
  - Lot arithmetic is worked on the measured net developable acres, the same figure as the usable-acreage card.
  - Draft letters name only what the recipient decides on. The groundwater district is no longer told an electrical load.
  - The budget leaves the land out where the roll's land figure is not a market figure (Mills, $0.62 an acre; Erath,
    $3.46 an acre), and says why.
  - The counties table and the closing card were made readable, and the market card is titled for what it shows.
- **Scratch database only:** a portal store separate from production holds the demonstration project, the saved search,
  the memos and one draft letter. Nothing was sent, purchased, published or deployed.

The enrichment passes run for the sixteen counties (schools, services, growth, power and water) were recorded in the local
index. Some passes could not run on this host for lack of a local layer: fiber, designations, energy, buildings, zoning,
and some groundwater-database reads.

## Conditions from the earlier notes, rechecked

| Earlier note | Now |
|---|---|
| Burnet coverage missing | Loaded: 147 large tracts; Burnet B0584-0000-00002-000 is in the film |
| Constraint layers incomplete | FEMA NFHL, NWI wetlands, USGS 3DEP slope and HIFLD transmission lines measured on all 16 outlines |
| Wetlands or transmission inputs unavailable | Both read: NWI through its map service, HIFLD lines locally |
| Well-source links incomplete | The water desk lists TWDB drillers' reports around each tract. No original report was opened on camera, and the links were not tested for this delivery |
| Monitor inactive | The saved search is set to monitoring, and its last run (18 October, 03:07) is shown. No scheduled re-run was observed during the recording, and the films do not claim one |
| Parcel-map tiles incomplete | Not used: the regional map draws county boundaries and the 16 tract points; the tract pages draw each outline on NAIP |

## What the films and memos do not claim, and what is missing

- **County records.** None of the sixteen counties' clerk records is in the records desk yet. That acquisition is in
  progress, and the films say so. There is no chain of title, no instrument and no title opinion for any tract.
- **Data room and verification.** There are no title commitments, surveys, Phase I reports, geotechnical reports or
  utility letters for these tracts. The data room is shown empty. The verification workflow is shown only in its draft
  state: one letter drafted and saved, nothing sent, so no requested, received or verified state is demonstrated.
- **Internet.** The FCC broadband layer is not on this host. The page says "not read" for every tract.
- **Elevation.** The elevation data is USGS 3DEP at 10 m. There is no LiDAR point cloud, contours or 3D terrain, and no
  engineered grading.
- **Taxes and programs.** Tax rates, exemptions, rollback calculations, delinquency and housing or infrastructure programs
  are not shown. The market card shows Census, FHFA and USDA context and the roll's assessed value, kept apart in a value
  ledger.
- **Land figures.** The roll's land figure for Mills and Erath is not a market figure, so their budgets leave the land
  out. McCulloch has no land value on the roll.
- **Asking prices.** Asking-price evidence for lots is on file only for Kendall, Burnet and Blanco. The other counties
  show "none on file". Lot counts are arithmetic on net acres after a 60-foot street right-of-way, not a layout. Sell-out
  pace, required lot price, residual land value, IRR and NPV are not shown.
- **Power lines in the budget.** The development allowances price the transmission and interconnection lines for the
  residential profile's 10 MW single load, and the page flags it: lots are usually served by the cooperative's
  distribution line extension.
- **Acreage gaps.** Four tracts' drawn outlines differ from the roll's acreage by 20% or more, and the film says so for
  each: Mills (+42%), McCulloch (−50%), San Saba (−36%) and Menard (−20%). The pages measure the outline and show both
  figures.
- **Hospitals and fire stations** come from the HIFLD layers, whose vintage was not checked. Kendall's nearest hospital is
  listed as the Kerrville VA at 22.9 miles, and a newer hospital may be missing.
- **Imagery.** The aerials are USDA NAIP, 2022 (and 2012 for change), at 0.6 m. They are dated aerial photographs, not
  live or satellite imagery.
- **Screening, not findings.** Every tract page is a screen of public layers on the appraisal district's drawn outline. It
  is not a survey, wetland delineation, flood study, title search, feasibility finding or approval. Being inside a water
  service area is not a commitment to serve.
- **The short film's project list.** It shows its acreage column as "Acres". The full film's later take labels it "Acres
  (index)", the index's outline figure.

## Rendering again

`platform/video/ctx/README.md` gives every step: the scratch portal in the presentation mode, the demonstration project, the
narration built from the portal's own responses (`build_narration.py`), the Kokoro voice (`tts.py`), the recording
(`record.py`), the assembly (`assemble.py`), the transcript (`transcript.py`) and these deliverables (`deliverables.py`).
