# Water intelligence

## Completion water (`platform/subsurface/water.py`)

**Reported.** A FracFocus disclosure's base water (US gallons) over its well's gross perforated interval: gallons and
barrels per perforated foot, for every completed horizontal in the scene with both. Shown as reported.

**Estimated.** A planned completion's water: the comparables' intensity (low = 10th percentile, median, high = 90th)
times a lateral length the user states, or, for a permit with no completion, the lateral its constructed path
implies. In gallons, barrels, acre-feet and cubic metres, and as a rate over a stated number of days.

Never said: that a permit will be drilled or when; that the water is fresh (a job may be supplied with produced or
recycled water: what FracFocus 4.0 tables file about it is read in `sources.py`, below); that any supply is available.

Around Section 70 the comparables are the scene's completed horizontals with a disclosure; the Water view lists
them by completion year.

**By landing unit and operator number.** The reported intensity again for each landing unit (read against the
interpolated tops, an inference) and each operator number (the number of record on the well's lease in the month of
its job, else the first after it): count, median, 10th and 90th percentiles and the base water reported in all; a
well without the key is kept apart as not on file.

**Pads.** Horizontals whose surface locations lie within 300 ft of another's are read as sharing a pad (single
linkage): an inference from the locations on file, not a pad record. Round Section 70 the same twelve pads of two to
eight wells come out at any distance from 100 to 500 ft, holding 59 of the 64 horizontals. Each pad gives its
drilled wells' reported base water and, for its permits, the demand estimated at the comparables' intensity (low,
median, high), never a forecast.

## Groundwater in 3D

The drillers' reports (TWDB SDR) within the scene: each water well drawn from the ground to its borehole depth, its
screened intervals as thicker segments, its reported water levels as markers, with its test yields in the hover
and the Water view. A driller's report gives depths below land surface and no elevation, so each is drawn from the
scene's ground level, said so. Nothing here infers sustainable supply, a water right, contamination or any
connection between a water well and an oil or gas well from proximity.

## Injection and disposal wells (`platform/subsurface/uic.py`)

The Commission's UIC records round the property (`GET /uic`): each well's UIC and API numbers, its type (disposal
into a nonproductive or a productive zone, secondary recovery, storage), its permit's dates, the permitted
interval, rate and pressure, and what its H-10 reports carried in the store's twelve-month window. The Layers
panel draws each permitted interval below the scene's ground (orange disposal, green recovery), and the unit its
top and bottom lie in is read against the interpolated formation tops, an inference. Round Section 70: four wells,
two disposing into the San Andres, one below the deepest mapped top, one recovery injector across the Spraberry
and Wolfcamp. A permit is not an injection: a permitted rate is not a volume injected, and a reported volume
against a permitted one is a ratio, never spare capacity. The injection well's own ground is not held, so its
interval hangs from the scene's ground, said so. Nearness proves nothing about connection, integrity or
contamination. The screener takes a distance from a disposal well.

## Groundwater protection at the wells (`platform/subsurface/protection.py`)

Each well's own records side by side (`GET /protection`): the depth to which usable-quality water must be protected,
as the Groundwater Advisory Unit's letters set it (the latest dated letter's, with the letters' years and whether
field rules apply); the surface shoe from the casing store, which holds wells completed since 2014 and picks the
surface string by its own stated rule; the casing strings as filed; the latest H-15's base of usable water and test;
and a plugged bore's latest W-3, with where its plugs lie against its own usable-water depth and the letters'. With
a shoe and a depth both on file, where the depth lies against the shoe under Statewide Rule 13's 200 ft (16 TAC
3.13(b)(1)(B)(i)): within the 200 ft above it, more than 200 ft above it, or below it, the classes
`protectiondepths.against_casing` counts. No well completed before 2014 is read against the rule, which applies from
that year; a letter dated after the completion is said so. And the distance from the protection depth down to the
completed interval (the shallowest perforation, placed on the path by measured depth, or a horizontal's landing,
estimated for a permit), with the interpolated tops between. The Layers panel draws the depth (blue) and the shoe
(amber) as rings on each well's own path; the inspector, the well report and the Water tab carry the figures. Round
Section 70: 91 letters (300 to 1,600 ft, median 350), 65 shoes, 64 read against each other: 24 within the 200 ft
above the shoe, 39 more than 200 ft above it, 1 below it; 8 H-15s and 17 W-3s; the completed intervals lie 6,851 ft
or more below the protection depth (median 8,436 ft, 84 wells); one disposal well's own letter lies 3,900 ft above
its permitted interval.

These are filed figures side by side, never a finding about a well. A protection depth is what the letter of its
date found: not today's determination, which can deepen, nor the base of fresh water, nor a measurement of the
aquifer. A shoe is the depth its operator reported, and the district director can approve a deeper one. A depth
below the shoe is not a finding that water is unprotected (a deeper string can cover it), nor is a depth within the
200 ft a finding that it is protected. A W-3 is the operator's report of the plugs set, not a test of them. The
distance to the completed interval is arithmetic on filed and inferred depths, not a measure of isolation,
connection, contamination or integrity.

For work near the surface the viewer keeps a depth window: from and to, in feet below the scene's ground, with a
Shallow preset from the surface to 3,000 ft at 4× vertical exaggeration or more (the water wells, the protection
depths and the surface casing). It clips the scene both ways and leaves undrawn the formation surfaces lying wholly
outside it; it is kept in saved views, links and stories.

## Water-supply scenarios (`POST /economics/water`)

Preliminary revenue and costs for a source serving the area's completions, in three cases: the demand's low, median
and high. The demand is the permits here with no completion on file at the comparables' intensity, a stated lateral
and well count, or a figure the person states. The volume served is the demand times a stated share, no more than
the source's stated deliverable rate over the delivery window; that rate is never assumed, and where it is not stated
the result says the volume is checked against no supply. Energy is the lift over the pump's efficiency at a stated
power cost; the lift is stated, or the drillers' reports' median latest level plus their median test drawdown, said
as a reference and not any source's pumping level (with no drawdown reported, said to be too low). Transfer,
trucking, pipeline, storage and operating expense are stated or labelled examples. The answer: gross revenue, net
cash flow (undiscounted), the break-even price a barrel and the break-even volume. Never a contract, a quote, a
supply commitment, or evidence that the water exists, may lawfully be produced, or would be bought.

## Opportunity alerts (`platform/subsurface/alerts.py`)

A person saves a supply location to watch, stating everything about it: where it is, a label, what it can deliver
(barrels a day, the owner's own figure), the farthest it would move water, the counties it serves and operator numbers
to watch (if any), the least demand worth a look, and the date from which permits count as new (a year before the
records were taken, unless stated). Read from the wells store each time the alert is looked at:

- the horizontal permits with no completion on file within the distance, issued since the date, each with the planned
  lateral its locations and permitted depth imply (the same construction as the 3D scene's planned wells);
- the completion water a lateral foot that the completed horizontals within the distance disclose (10th, 50th and
  90th percentiles), and so the demand range the permits would carry;
- the alert's sentences (how many permits, their combined planned lateral, the demand range, and that freshwater
  requirements and timing remain unverified); it is due when a permit not yet acknowledged matches and the median
  demand reaches the stated least demand;
- a research priority from 0 to 100: a weighted sum of factors between nought and one (new permits against eight,
  their lateral against 80,000 ft, nearness, median demand against a year of the stated supply, how many completions
  the intensity rests on, the share issued in the records' last 180 days, the share with a lateral worked out), every
  weight stated. Existing infrastructure and regulatory considerations are listed as not scored, never given a
  value. It is a priority for where to look first, not a valuation, a likelihood or a forecast. The supply's
  groundwater district on TCEQ's layer is said in the alert's notes (`districts.at_point`), its rules not scored,
  and, where an area's read of the Commission's pipeline layer reaches the supply, the nearest line in service of each
  commodity (`pipelines.near_point`), never scored: nearness is not capacity or a right to connect.

The held permit record carries no operator number, so an operator filter is said not to apply. A person marks the
permits seen (only later ones are new), adds notes (research tasks, calls made) and keeps a follow-up status
(watching, researching, in discussion, closed). Nothing is sent. Around Section 70, within six miles since
2025-11-08: 25 permits, 327,744 ft of planned lateral, 12.9 to 18.5 million barrels at the 565 nearby completions'
intensity.

A sweep (`POST /sweep`, or `notices.py` for a scheduler) keeps a notice of the permits near each saved supply that
were neither acknowledged nor noticed before, once each; nothing is sent by default.

## Aquifer tops (`platform/subsurface/aquifers.py`)

TWDB's BRACS stratigraphic picks (a hydrogeologist's reading of a log at each well, as a depth below land surface;
the release of 2026-10-28, read through `platform/etl/aquifergeology.py`) at the wells within 15 miles, each turned
to an elevation with that well's own land surface elevation and interpolated the way the formation tops are: inside
the picks' hull, each pick left out in turn to cross-validate, a pick far from what its neighbours say set aside and
listed. A top at the land surface is not drawn.

Round Section 70, 29 BRACS wells (the nearest 3.1 miles from the property's centre) give the Upper Dockum's top (the
Ogallala's base where it is present), the Lower Dockum's top and the Permian redbeds' top (Dewey Lake or Rustler),
which is the Dockum's base: 78, 344 and 1,282 ft below the scene's ground at its centre, each within about 42 to 49
ft by cross-validation. The Water tab sets the Dockum's base beside the Groundwater Advisory Unit's protection
depths at the scene's wells; filed figures and an interpolation side by side, never a finding. Not a TWDB surface, a
groundwater availability model, the base of usable-quality water, or a finding of water quality, yield or
availability.

## Groundwater observations (`platform/subsurface/groundwater.py`)

The water wells TWDB's Groundwater Database (GWDB) holds within a radius of the property, the water levels measured
at each over the years and the quality samples taken at each, cut from the GWDB tables held on this machine (TWDB's
nightly download, parsed by `platform/bulk/build_gwdb.py`; the zip of 2026-12-12) into a small committed extract,
`data/subsurface/groundwater/martin-sec70.json.gz` (346 wells within 15 miles, 6,928 readings at 240 of them, 269
samples at 180; 75 KB). The owner, the driller, other well numbers and the remarks are not kept; a well is named by
its state well number.

A reading is one depth to water below the land surface at one well on one day, with TWDB's status for it. A change
at a well is reckoned only from publishable readings without a remark (a remark says the reading may not be a static
level); a row with no measurement is counted, never read as nought. Across wells, the change is read only at wells
read in both years (each one's first usable reading of the year), from the latest year at least three were read, and
never from fewer than three.

A sample is one well's water on one date. Six analytes are kept from TWDB's own parameter codes: total dissolved
solids, chloride, sulfate, nitrate as nitrogen (nitrate reported as NO3 converted, the factor stated), fluoride and
arsenic, a total determination before a dissolved one. A less-than result is kept as its limit and never compared
with a standard; only a measured value is named above one. The salinity classes are TWDB's (its BRACS lookup), and
the standards EPA's as the GWDB chemistry store states them: the primary MCL is health-based, the secondary standard
is not.

Round Section 70, within 10 miles: 85 wells, the nearest 1.59 miles from the property's centre; levels measured at
56 (23 are still measured) and samples at 41. At the 20 wells read in both 2016 and 2026 the water stood a median
3.4 ft deeper (from 3.3 ft shallower to 19.7 ft deeper; deeper at 16, shallower at 4). The latest total dissolved
solids: 12 fresh, 23 slightly saline and 4 moderately saline by TWDB's classes, sampled from 1938 to 2024; the two
nearest sampled wells, about two miles away, read 3,304 and 2,584 mg/L in 1990. The Water tab gives the table of
changes, a hydrograph of the nearest wells with five or more usable readings (readings more than three years apart
left unjoined), the wells nearest first and every reading as CSV; the layer draws each well inside the scene from
its land surface to its depth, coloured by its latest total dissolved solids, with its last usable water level.

Not the property's own water, depth to water or quality; not proof of a sustainable supply; and not a sign that any
oil or gas well is hydraulically connected with, or has affected, a water well. TWDB: most well locations are not
verified by state staff and may be inaccurate. Another place needs its own extract: `python3
platform/subsurface/groundwater.py --name NAME --lat .. --lon .. --miles 15`.

## Groundwater districts (`platform/subsurface/districts.py`)

The groundwater conservation districts whose polygons reach within 20 miles of the property, from TCEQ's layer of
the districts (`data/overlays/gcd.geojson`, read from TCEQ's map service on 2026-11-06 by the water work; the newest
boundary change recorded on it is of 2025-12-17): which district holds the property's centre and what share of the
property's drawing each holds, each district's nearest edge from the centre, and each boundary inside the square as
lines in the scene's own frame, drawn on the ground so the county and basin overviews sit over them. Round Section
70: wholly in Permian Basin UWCD; its edge, where Mesa UWCD begins, 6.5 miles north; three districts within 20 miles
and eight within 40.

TCEQ's drawing, not a survey; districts change by election and statute. Which rules apply to a well is the
district's to say, and what a district's rules say about oilfield water is the water work's, read in the property
workspace's water read. A place outside every district on the layer is still under the Commission's and TCEQ's
rules.

## Each surface shoe beside the deepest water well (`protection.py`)

For each well with a surface shoe on file, the deepest water well within a mile of its surface location, from the
drillers' reports in the scene and TWDB's Groundwater Database round it, with how far the shoe lies below that
well's reported depth (negative where the water well's depth reaches below the shoe). Round Section 70: 52 of the 65
wells with a shoe have one; the shoe lies a median 1,299 ft below it (from 155 to 1,886 ft), and at none does a
water well's reported depth reach below the shoe. Reported depths side by side: neither is a finding about a well's
casing, cement or integrity, and a water well nearby is not proof of water there to protect; the protection depth
the letters set is the measure Rule 13 reads.

## Where the completion water comes from (`sources.py`)

**Filed.** FracFocus 4.0 lets a disclosure file where its water came from: each category in FracFocus's own words
with its percent of the job's water. `GET /sources` weighs each filed table by its job's base water, for the scene's
county by the year a job ended and for the jobs within 6 mi of the property. A job that files no table is counted
apart as unknown, never as fresh water; a table short of 100% shows what it leaves out as not stated; the table has
no category for recycled water. In Martin County 387 of the 656 jobs with base water that ended in 2025 filed a
table, and those tables put 67.1% of their water as produced water, 32.0% as groundwater under 1,000 TDS and 0.9% as
groundwater over it; within 6 mi of Section 70, 79 of 554 jobs since 2017 filed one, 52.1% groundwater under 1,000
TDS and 47.9% produced water.

**Estimated.** The planned demand within 6 mi (the alerts' construction: 25 horizontal permits with no completion on
file round Section 70, a median 15,231,000 bbl) set out in the newest full year's filed county mix, with the share
the tables class as under 1,000 TDS beside it and the 41.0% of 2025's jobs that filed no table said as unknown. An
illustration in that mix, labelled so: never a forecast, a purchase or a demand for fresh water.

**Operator numbers.** The numbers on the county's bores (the operator store's map of each bore to the number it is
on now, or was on last) with FracFocus jobs since the county's first filed table, each with its jobs, how many filed
a table, the tabled water, the produced-water and under-1,000 TDS shares, and its active bores in the county; the
fifteen with the most tabled water are shown, each linked to its profile. In Martin County 22 numbers have such jobs
and 15 filed a table: some put most of their tabled water down as groundwater under 1,000 TDS, others all as
produced water. Every job since 2017 goes to one number or is counted as not placed (58). A number may not have
completed a bore it operates now, and a share is what its jobs' tables filed: not what it will use or buy, and not a
contract or a customer. Numbers only.

**Round the property, each kind apart, by number only.** TWDB drillers' reports filed for rig supply and fracking
supply within 5 mi (376 round Section 70); disposal wells reporting daily injection through TexNet within 5 mi (14,
with 43,790,625 bbl reported from August 2025 to July 2026); TCEQ-mapped permitted wastewater outfalls within 25 mi
with what each reported discharging in EPA's discharge monitoring reports (2, the nearer a mean 0.879 MGD in fiscal
2026), with no register of Chapter 210 reuse authorisations held; pending applications to discharge treated produced
water within 50 mi (1); and University Lands' published charge for water from its own land ($0.55 a barrel from
January 1, 2026). No holder's, permittee's or applicant's name is carried. Each kind says what it is not, and none
is a supply, a price paid, a contract or water available to anyone.

## Supply leads near planned activity

`supply.py` and `GET /supply` (brief section 18): the tracts round the property on the Commission's survey drawing,
by number, each with the horizontal permits with no completion on file within 6 mi of its centre and the demand
range the area's disclosed completions imply (the alerts' construction), the TWDB wells within 2 mi (how many with
levels, the median latest depth to water, their aquifers, the latest salinity classes), the drillers' reports within
1 mi, the district on TCEQ's layer and the nearest pipeline in service on the Commission's layer. Sorted by the
planned demand near each, then the permits; never scored. Five questions and five things to verify go with every
lead. Round Section 70: 56 tracts, 53 with permits within 6 mi. Research leads: not a supply, a seller, a price, a
permit or a right to produce water; who owns a tract and its groundwater is not read here.

## Not yet built

Existing infrastructure and a district's rules as scored factors in the alerts' priority (the district and the
nearest pipeline in service of each commodity are named beside each alert, unscored, until a source is agreed).
Water transfer lines are not on the Commission's pipeline layer, so none is shown and none is ruled out.
