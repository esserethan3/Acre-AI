# Land records desk (2026-10-08)

The portal has a land records desk under **Land records** in the rail. It is
modelled on the land-desk design mockup: find the abstract, search the records,
open the matched tract, then work through its documents, a machine reading of
each one, the analysis, the pay zones and wells, and the runsheet.

Code:

- `platform/portal/landrecords.py`: surveys, parcels, wells, permits and pay zones.
- `platform/portal/waterdesk.py`: water wells and water availability (the Water tab).
- `platform/portal/instruments.py`: instruments, matching, reading, analysis and the runsheet.
- `platform/portal/records_sample.py`: the sample instrument set.
- `platform/portal/static/records.js` and `records.css`: the views.
- `platform/portal/test_records.py`: offline checks, run in CI.

## What is live and what is a sample

| Part | Source | Status |
|---|---|---|
| Original surveys and abstracts (abstract, survey, block, section, outline) | RRC public map service, Surveys layer (the GLO's original surveys). 311,195 surveys statewide | Live, all 254 counties |
| Parcels drawn inside a survey | TxGIO StratMap land parcels (identify by envelope). Account id and areas only | Live |
| Wells on and around a tract (API, RRC status, location), horizontal laterals, pipelines | RRC public map service. 1,397,367 wells located statewide | Live |
| Each well's operator, lease, profile, total depth, spud and completion dates, and the fields (reservoirs) it was completed in, with their permitted depths | RRC Drilling Permit (W-1) query on webapps2.rrc.texas.gov, one well at a time with a 1.2-second pause | Live, cached under `cad_local/records` |
| Recorded instruments (deeds, leases, releases, easements, pooling, liens, probate, plats) | County clerk index rows, in the format `platform/etl/deeds_clerk.py` stores (`cad_local/<County>.instruments.json`) | No county loaded yet |
| The Midland instruments shown in the film | `records_sample.py`: 14 fictitious instruments on Section 13, Block 41 T1S, A-334 | **Sample**: watermarked and labelled everywhere |

The sample set appears only when someone asks for it, and only on a tract
whose county has no clerk rows loaded. Every party is named so it reads as
fictitious (Sample, Example, Demo, Specimen, Placeholder). The sample is
labelled in four places:

- the page banner;
- every row;
- every page image ("SAMPLE" watermark and a footer notice);
- the runsheet exports.

The pages are drawn from text, then read back by OCR. The reader never sees
the source text.

## How an instrument is matched to a tract

| Label | Rule |
|---|---|
| EXACT | The legal description names the tract's survey unit: its abstract or survey, **and** its section and block (or survey number). |
| ABSTRACT | It names the abstract or survey only, so it may cover another part of it. |
| NAME ONLY | No legal description on the row names the tract, but a party on it is in the tract's EXACT chain. An example is a blanket lien ("all lands of grantor in the county"). A person should look. |

A tract's own surveys come from intersecting its boundary with the RRC survey
outlines. A survey is marked EXACT on the overview when the appraisal
district's own legal text names that abstract, or that section and block.
The roll's legal text is parsed on the server and never served.

## Reading

- Each page image is read by tesseract, which gives word boxes and confidences.
- Rules for each instrument type then pull out:
  - parties, date, primary term, royalty and the land;
  - mineral reservations, pooled-unit acreage and easement width;
  - every reference to an earlier instrument.
- Each value carries the mean OCR confidence of the words it came from. Its
  words are highlighted on the page: green for parties, amber for terms, teal
  for land, purple for references.
- Two things go under "Needs a human look":
  - a line read below 85% (or with a word below 60%);
  - a reference to an instrument that is not in the set.
- Every reading says it was done by software, not a person, and is not legal
  advice or a title opinion.

## Analysis and runsheet

- **Chain of title**: the conveyances (deeds and probate) in order. Each
  grantor is checked against the grantee before it; an estate counts as its
  decedent.
- **Leases**: what became of each one, judged by:
  - releases (full or partial) that cite its volume and page or instrument
    number;
  - assignments and pooling designations that cite it;
  - the date its primary term ended.
- **Flags**, each pointing to the rows behind it:
  - a lease past its primary term with no release found, with the RRC's active
    wells on the tract stated beside it, because a lease may be held by
    production;
  - a pooled unit that covers only part of the tract;
  - a mineral reservation in a deed;
  - a blanket lien and its release;
  - a gap in the chain;
  - a reference to an instrument not in the set.
- **Runsheet**: number, instrument, dated, filed, volume and page or
  instrument number, parties, effect on title (in words, from the reading),
  match, and the workspace's own notes (`records_notes`). It exports to CSV,
  Excel and PDF, headed "A working list for a landman or attorney, not a title
  opinion."
- **Copy request**: the selected instruments' pages at the statutory
  non-certified copy rate (up to $1.00 a page, Local Government Code
  §§118.011, 118.0145). It is saved as a draft (`copy_requests`). Nothing is
  ordered, paid or sent from the portal.

## Water: water wells and water availability

Each tract has a **Water** tab.

**Water wells.** These come from TWDB's Submitted Drillers' Reports.

- **Locations:** the TWDB WellReports map service, asked once per tract and
  cached. It gives use, completion date, borehole depth, the injurious-water
  flag and whether a plugging report exists. Owner name and address fields are
  never requested.
- **Detail:** the SDR full download (`data/water/sdr_tech/`). It gives:
  - the depth to water measured while the well was made;
  - the yield and the kind of test behind it;
  - the water-bearing strata, in the driller's own words.

Only supply wells are shown: domestic, irrigation, stock, public supply,
industrial and rig supply. Soil borings, monitor wells and test holes are
counted apart.

**Water availability.** These are the site page's own water lines, grouped by
a buyer's four questions:

- **Who serves it:** the water system, CCN release screening, wastewater
  capacity, public water sources and source-water protection.
- **What the aquifer allows:** modeled available groundwater, desired future
  conditions, aquifer condition, pumpage, recoverable storage, brackish
  evidence, aquifer geology and the groundwater model.
- **What the region plans:** the state water plan, the planning area and
  county water use.
- **Conditions now:** drought, the nearest reservoir, springs, the stream
  gauge, rainfall and evaporation.

Each line keeps its own caveats. None of it is a will-serve letter, a permit or
water allocated to the tract.

**What a report is and is not.** A driller's report is evidence that somebody
drilled there for that use on that date.

- The water level was taken while the well was being made; it is not today's
  level.
- A test yield is not a sustained rate, and most yields are the driller's
  estimate.
- The digitised record starts around 2000, so a blank is silence, not proof of
  no water.

For the Comal tract in the film (780802000100, 1,515 acres), within 2 miles:

- 177 supply wells, 8 of them on the tract;
- water found at a median 370 ft, in wells drilled to a median 820 ft;
- a median reported yield of 13 gpm, mostly estimates;
- SJWTX's water CCN covers 100% of the tract;
- Comal County's modeled available groundwater is 43,088 acre-ft/yr from the
  Trinity.

## Pay zones

- Each well's reservoir is the word in its RRC field name's parentheses: LOWE,
  WEST (STRAWN) is Strawn. For "(TREND AREA)" and the like, it is the field's
  own name: SPRABERRY (TREND AREA) is Spraberry.
- The year is the completion date the RRC records.
- Depths are the middle half of the permitted completion depths. A permit's
  depth is sometimes the well's total depth, so the extremes are left out.
- A regulatory field is not a log pick, and a completion says nothing about
  what still produces or who owns the minerals.

For Midland Section 13, Block 41 T1S (A-334, 641 acres):

- The RRC locates 32 wells on the tract (30 active) and about 600 more within
  two miles.
- Every on-tract well with permit detail was completed in the Spraberry and
  the Strawn between 2011 and 2013.
- Newer horizontal wells nearby kept completing in the Spraberry into 2025.

## What is never fetched

- **webapps.rrc.texas.gov.** Its robots.txt disallows all automated retrieval,
  and it hosts the completion packets and the permit images. Their links are
  shown for a person to open.
- **Clerk images.** No images are bought or ordered.
- **The appraisal roll.** Its owner names, addresses and legal text stay in
  the county file (`app.py`'s rule). "Owner or party" search reads recorded
  instruments only.

## Limits

- No county's clerk index is loaded, so documents, reading, analysis and the
  runsheet run on the sample set until one is.
- A survey outline is the GLO's digitised drawing, not a boundary survey.
  Accounts count as "drawn inside" a survey when most of the account, or at
  least 5 acres of it, is inside.
- The pay-zone view depends on the permits fetched. A tract's view says how
  many located wells have RRC detail. Older wells with no online W-1 fall back
  to the wellbore query (field and depth only).
