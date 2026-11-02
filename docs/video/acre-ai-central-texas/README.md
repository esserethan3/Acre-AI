# Acre AI: land for subdivision, tracts of 2,500 acres and more in eighteen Central Texas counties (2026-10-18)

Two films for land developers who buy ground for large residential subdivisions and master-planned communities, recorded
live in the running portal on 18 October 2026 in its developer presentation mode. Everything on screen is a public record or
a measurement with its source.
- **No scores.** No score, readiness, weight, rank, tier, grade or recommendation from the scoring model appears on a
  screen, in a memo, in an export or in the narration.
- **No dollar ranges or Acre valuations.** Development-allowance ranges, lot asking-price bands and Acre's own valuations
  of a tract are off the property screens and memos too.
- **Excluded and included subjects.** Oil, gas, petroleum and mineral-rights subjects are left out. Groundwater, water
  supply, and surface, drainage and electric easements stay in.

This is the second cut. It replaces the first (commit `3141db10`, sixteen counties at 500 acres and more). Ethan asked for
three changes:
- Tracts of 2,500 acres or more only.
- No scores shown on properties. Dollar ranges count as scores.
- Llano and Gillespie counties added.

| Film | Length | Format | Chapters |
|---|---|---|---|
| `acre-ai-central-texas.mp4` (the full demonstration) | 28:05 | 1920×1080, 30 fps, H.264 + AAC; captions burned in and as a soft track | 12 |
| `acre-ai-central-texas-short.mp4` (the introduction for first contact; it points to the full film) | 4:02 | the same | 6 |

The MP4s are build output. They are delivered with this folder and are not committed. Portal responses play at twice
their real speed, and the opening card says so.

## The county records: all 254 counties, in progress

Both films make this point in their first chapter and again at the close. The home screen's records card, highlighted on
camera, reads:

> Acre AI is acquiring the official public records of all 254 Texas counties, going back to sovereignty for each county.
> That work is under way: Martin County's archive is in the platform and being read now, and the county clerks are in the
> quoting stage. The counties in this demonstration are not in the records desk yet. When the acquisition is complete, the
> platform will carry up-to-date official records for every county.

- **Full film:**
  - Chapter 1, "County records", runs from 0:44.2 to 1:27.0.
  - The close at 27:51.2 says: "Eighteen counties today. All 254, from sovereignty, as the records arrive."
- **Short film:** chapter 1 runs from 0:19.0 to 0:49.9, and the close is at 3:46.3.
- **Records desk:** in the Lampasas walkthrough (9:39), the desk opens the tract by its survey and abstract. It says
  plainly that Lampasas County's clerk records are not loaded yet.

## Files

| File | What it is |
|---|---|
| `../acre-ai-central-texas.srt`, `.vtt` | The full film's captions (245 cues) |
| `../acre-ai-central-texas-short.srt`, `.vtt` | The short film's captions (35 cues) |
| `transcript.md`, `transcript-short.md` | Every narration line as spoken, with its film time, under its chapter |
| `coverage.md`, `coverage.csv` | The county coverage table for all 18 counties. For each: the index's count of tracts of 2,500 acres or more, the search's count, and the tract followed. For a county with a tract, its acreage on the roll and on the outline, its net developable acres, water and jurisdiction, any layers not measured, and where it appears in each film. For a county without one, why it has none, and where each film names it |
| `checklist.md` | Features A to T: what is shown, in full or in part, where in each film, and what is missing |
| `sources.csv` | The source ledger: 30 publishers and layers behind the tract pages, with the date each store was built, its stated limitation, and the tracts it touches |
| `exclusion_check.txt` | Every word in every delivered file that names a score term or an excluded subject, with its context. It was read in full (see below) |
| `memos/<County>_<account>.md` | The fact memo for each of the seven tracts, as the portal writes it in the presentation mode. The HTML and PDF versions, which carry the aerial, are delivered with the films |
| `exports/` | The exports the film shows: the search's 17 tracts and the project's 7, each as CSV, Excel, GeoJSON and KML |

The tooling and how to render the films again are in `platform/video/ctx/README.md`. The selection rule, the reason each
tract was chosen, and the reason each county without one has none, are in `platform/video/ctx/selection.json`.

## Chapters

### Full film (28:05)

| Starts | Chapter | What it shows |
|---|---|---|
| 0:00.0 | Acre AI · Central Texas | The title card: what the film is, how it was recorded, and what it leaves out |
| 0:44.2 | 1. County records | The records card on the home screen: all 254 counties back to sovereignty, in progress |
| 1:27.0 | 2. The region | The eighteen counties on the Census Bureau's boundaries and the index's tracts of 2,500 acres or more in each. The seven followed, tested against the county lines. The eleven counties without one, named with the reason |
| 2:41.7 | 3. Search | A sentence search: the chips it understood and two stated defaults. The 17 tracts that meet it, listed by county with no ranking (each with its drawn outline where that is what counts), and the export |
| 3:50.5 | 4. Walkthrough: Lampasas County | One tract in full: identity and acreage; NAIP aerials and change; usable acreage and frontage; the evidence checklist; water and the water desk; wastewater, soils and hazards; power and internet; surroundings; market and the roll's value; lot arithmetic; the entitlement timeline; the county's rules; the records desk; a draft will-serve request; the data room; the fact memo |
| 10:43.8 | 5. Walkthrough: Bell County | The same page for the largest tract, with floodplain, floodway and wetland on the outline |
| 15:57.3 | 6. Walkthrough: Gillespie County | The same page for one of the two counties Ethan added. No mapped public road beside the boundary, and the county's 6-acre minimum lot leaves 5-acre lots out |
| 21:08.8 | 7. Every county | The other four tracts (Mason, Kimble, Burnet, Blanco), one each: the checklist, the outline against the roll, net developable acres, water, wastewater and soils, electric service. Then the eleven counties without one |
| 26:34.7 | 8. Compare, projects and monitoring | The three walkthroughs side by side with no ranking; the seven in one project; the saved search with monitoring on |
| 27:06.9 | 9. Memos and exports | Every tract's memo in the workspace; the project's exports |
| 27:25.6 | 10. Limits | What it is, what is still open on every tract, and what it does not claim |
| 27:51.2 | Close | Eighteen counties today; all 254 as the records arrive |

### Short film (4:02)

| Starts | Chapter |
|---|---|
| 0:00.0 | Acre AI · Central Texas |
| 0:19.0 | 1. County records |
| 0:49.9 | 2. The region and the search |
| 1:33.8 | 3. One tract (Lampasas County, inside a public water service area) |
| 3:02.3 | 4. Every county (Bell, Burnet, Kimble and Gillespie; compare; the project) |
| 3:46.3 | Close |

## The seven tracts, and the eleven counties without one

A tract counts when either of two figures is 2,500 acres or more:
- the appraisal district's legal acreage, or
- the tract's own drawn outline in the state parcel layer.

An outline more than half again the roll's figure is not counted, because it is more often a merged polygon or a
neighbour's than the account's own. Each qualifying tract was screened so that the subjects the film leaves out are not on
it, and measured live on its own outline. The largest that passed in each county was kept. No score, rank or model output
was read.

| County | Tract | Acres (roll / outline) | Why this one |
|---|---|---|---|
| Lampasas (walkthrough) | 20598-010-000-00 | 3,441.1 / 3,459.4 | The only Lampasas tract at this size clear of the excluded subjects; inside Corix Utilities Texas Inc's water service area |
| Bell (walkthrough) | 532672 | 4,218.7 / 4,201.5 | The largest Bell tract |
| Gillespie (walkthrough) | A0511-0023-000000-00 | 3,113.5 / 3,098.1 | Gillespie County's only account at 2,500 acres or more on the roll |
| Mason | 00531-02-00000 | 2,499.5 / 2,541.3 | Counts by its own outline; the roll is half an acre short |
| Kimble | 19353 | 3,723.4 (mapped; the roll records no acreage) / 3,737.6 | The larger of Kimble's two |
| Burnet | B0929-0000-00013-000 | 3,882.5 / 3,870.9 | The largest Burnet tract clear of the excluded subjects |
| Blanco | 26870000001323001 | 2,359.5 / 3,036.7 | Counts by its own outline (29% over the roll) |

| County | Why none is shown |
|---|---|
| Erath, Brown, Kerr | Each has two tracts of 2,500 acres or more, and every one carries the subjects the film leaves out: Railroad Commission wells on the tract, laterals or pipeline crossings |
| Llano | No tract of 2,500 acres or more in the index; the largest is 2,320 acres |
| Comanche, Hamilton, Mills, San Saba, McCulloch, Menard, Kendall | No tract of 2,500 acres or more in the index; the largest are 1,822, 1,627, 2,164, 2,058, 1,476, 936 and 1,768 acres |

The films name each of these counties and put nothing in their place. The index holds the large tracts (500 acres and
more) the state's parcel layer carries; it is not a full county parcel inventory. None of the tracts is said to be for
sale, available, or represented by anyone.

**Two counts to read with care:**
- **Bell 119103.** This tract counts in the index's 17. Its roll acreage is 2,122.5, against an index outline of 2,631.4.
  But the state layer's own polygon for that account, found by its number, measures 97 acres. It is listed in the search,
  as the index holds it, and it was not followed.
- **Gillespie and McCulloch.** Gillespie has 21 accounts, and McCulloch one, whose index outline is 2,500 acres or more
  but over half again their roll acreage. Under the guard they do not count. Without it, Gillespie would have shown 21
  more "large" tracts that are merged or neighbouring polygons.

## How the excluded subjects were kept out

**Presentation mode.** The portal runs with `ACRE_PRESENTATION=developer` (`platform/portal/present.py` and
`static/present.js`). It:
- removes the scoring model's fields from every API response, and draws the search, map, tract, compare and project
  screens from facts;
- drops oil, gas and mineral fields and the sentences about them;
- leaves out blocks built for other kinds of project: industrial tax incentives, wholesale power prices, and the residual
  land value.

This cut also takes off:
- **Development allowances.** The low and high dollar figures, and the memo's allowances section.
- **Lot asking-price bands.** Lot scenarios show lot counts, street right-of-way and street length only.
- **Acre's own valuations of a tract.** The estimated acquisition (the roll times an assumed factor), the pasture
  average times the tract's acres, and a comparable-implied value. The value ledger keeps the roll's assessed value and
  the published market figures.
- **The default target's assumed 10 MW electrical load.** It is not a fact of the tract, so lines that rest on it are
  dropped, and the timeline's electric step no longer names it.

Unset the variable and restart, and the portal is as it was. No underlying record was changed.

**The exclusion check.** `exclusion_check.txt` lists all 172 matches in the 46 text, Excel and PDF files delivered, and
every one was read in context:
- **165 are disclaimers** that name what is left out ("no score, rank or recommendation", "oil, gas and mineral subjects
  are outside this memo", "statuses, not a score").
- **7 are the timeline's `verdict` field** in each tract's raw `site.json`. It holds the entitlement timeline's estimate
  in months, not a score.

Both films were checked line by line: a frame from each of the full film's 170 narration lines and the short film's 25
was compared with its caption. The screens were first sampled in two dry runs before the takes, which is where the last
fixes above came from.

## Production changes made for this cut

All of these are on branch `claude/real-estate-scoring-platform-ncahlg` (`b842fabb` and the commits after it):

- **The 2,500-acre rule.** The rule counts the roll or the drawn outline under the 1.5× guard (`criteria.ACRES_EITHER`).
  The region's count, the search's list, its county-by-county table and the exports all use the same basis. The search
  table shows the outline beneath the roll's figure where the outline is what counts.
- **Outlines measured correctly.**
  - Multi-part and holed parcels are now measured by ring winding. Before, Lampasas read 2,768 acres instead of 3,459,
    Burnet 2,501 instead of 3,871, and Bell 3,481 instead of 4,201.
  - The account's own polygon is found by its PROP_ID or GEO_ID, with a search around the roll's point when the point
    misses. Gillespie A0511 had been given a neighbour's 666-acre polygon; its own measures 3,098 acres.
- **Dollar ranges, valuations and the assumed load** taken out, as above. The tests are in
  `platform/portal/test_present.py`.
- **Llano and Gillespie** were enriched like the other sixteen counties (schools, services, growth, power and water). Some
  passes could not run on this host for lack of a local layer: fiber, designations, energy, buildings, zoning, and some
  groundwater-database reads.
- **Scratch database only.** A portal store separate from production holds:
  - the demonstration project;
  - the saved search;
  - the memos;
  - one draft will-serve request, saved on camera.

  Nothing was sent, purchased, published or deployed.

## What the films and memos do not claim, and what is missing

- **County records.** None of the eighteen counties' clerk records is in the records desk yet. That acquisition is in
  progress, and the films say so. There is no chain of title, no instrument and no title opinion for any tract.
- **Data room and verification.** There are no title commitments, surveys, Phase I reports, geotechnical reports or
  utility letters for these tracts. The data room is shown empty. The verification workflow is shown only in its draft
  state: one will-serve request drafted and saved, nothing sent.
- **Access.** Gillespie A0511 has no mapped public road beside its boundary, and the film says access is a question for
  the title company and the surveyor. Every frontage figure is a mapped centreline beside the boundary, not legal access.
- **Internet.** The FCC broadband layer is not on this host. The page says "not read" for every tract.
- **Elevation.** The elevation data is USGS 3DEP at 10 m. There is no LiDAR point cloud, contours or 3D terrain, and no
  engineered grading.
- **Taxes and programs.** Tax rates, exemptions, rollback calculations, delinquency and housing or infrastructure programs
  are not shown. The market card shows Census, FHFA and USDA county figures and the roll's assessed value.
- **Prices.** No asking price, closed sale or valuation of any tract is shown. Lot counts are arithmetic on net acres
  after a 60-foot street right-of-way, not a layout. Sell-out pace, required lot price, residual land value, IRR and NPV
  are not shown.
- **The entitlement timeline** is an estimate, labelled as one. Its steps are written for any large project. They
  include an electric service request and vertical construction, which a lot developer may not carry.
- **Hospitals and fire stations** come from the HIFLD layers, whose vintage was not checked.
- **Imagery.** The aerials are USDA NAIP, 2022 (and 2012 for change), at 0.6 m. They are dated aerial photographs, not
  live or satellite imagery.
- **Screening, not findings.** Every tract page is a screen of public layers on the appraisal district's drawn outline. It
  is not a survey, wetland delineation, flood study, title search, feasibility finding or approval. Being inside a water
  service area is not a commitment to serve.

## Rendering again

`platform/video/ctx/README.md` gives every step:
- the scratch portal in the presentation mode, and the demonstration project;
- the narration, built from the portal's own responses (`build_narration.py`);
- the Kokoro voice (`tts.py`);
- the recording (`record.py`) and the assembly (`assemble.py`);
- the transcript (`transcript.py`) and these deliverables (`deliverables.py`).
