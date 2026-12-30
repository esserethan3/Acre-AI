# The Entitlement and Permitting Timeline Engine

`platform/etl/timeline.py` reads a site's facts and the program asked of it
and writes the development sequence: every step with the authority that
decides it, what it waits on, and three durations — **best, expected,
difficult** — with the basis in words. The steps form a dependency graph;
the engine schedules them by earliest start and reads the critical path,
so the answer is one line — "energised and in service in about 57 months
in the expected case (best 35, difficult 89); the long pole is ERCOT
large-load interconnection (150 MW) and the TSP's studies → new substation
or bay, and the line tap" (the demo tract, asked at the end of 2026) — and
a table.

## The steps, and what turns each one on

| Step | Authority | When it appears | Best / expected / difficult |
|---|---|---|---|
| Title commitment and survey · Phase I ESA · geotechnical | a title company, an environmental consultant, a geotechnical engineer | always, in parallel from day one | 1–3 · 1–3 · 1–3 |
| Rezoning or specific use permit; site plan | the city's P&Z and council (LGC 211) | inside a city; a stamped zoning code means a rezoning, none means a confirmation on a default basis | 3/5/9 · 2/4/8 |
| The county's own rules on data centers | the commissioners court, after a public hearing | a data center in a county that is known to have any (Austin, Hood), outside a city; the plat and the civil design wait for it | Austin: its own target dates · Hood: 3/6/12 |
| Subdivision plat | the city (LGC 212, the 30-day clock), the city and the county under their ETJ agreement (212.007), or commissioners court (232) | always; the ETJ version adds a development agreement (212.172) | 2/3/6 · 3/5/9 · 2/4/8 |
| LCRA's watershed development permit | the Lower Colorado River Authority, or a city that has taken its ordinance over | the land drains to the Highland Lakes in Burnet, Travis or Llano County; the civil design waits for it | 1/2.3/6 |
| TCEQ's approval of the Edwards Aquifer plan | TCEQ's Edwards Aquifer Protection Program (30 TAC 213) | the tract's centre lies over the recharge zone, or in the contributing zone on five acres or more; the civil design waits for it | 1.4/3.9/5.8 |
| Water will-serve · groundwater operating permit · test well · a surface or reuse contract | the CCN holder · the district's board · a hydrogeologist · a river authority or city (TCEQ ch. 297) | the target asks for water: the CCN holder when one covers the tract, else the district (with a test well beside it), else a test well alone; a large data center adds the contract | 1/3/6 · 3/6/12 · 2/3/5 · 6/12/24 |
| Sewer will-serve · TPDES permit · OSSF permits | the sewer CCN holder · TCEQ Water Quality (30 TAC 305) · the county as TCEQ's agent (ch. 285), or LCRA along the Highland Lakes | a sewer CCN; else an on-site plant for a data center or industrial program; else septic | 1/3/6 · 9/15/30 · 1/2/4 |
| Large-load interconnection and the utility's studies → new substation or bay → a line extension | the utility and ERCOT, or outside ERCOT the utility and its grid's operator; the PUC for a new line's CCN (PURA 37.056) | 75 MW and above; the line when the nearest HV line is over 3 miles off; a verified utility answer's in-service date is read into the step | counted from the day on ERCOT's grid (16/25/37 at the end of 2026), 12/24/36 elsewhere · 18/30/48 · 18/30/48 |
| Electric service request | the utility | under 75 MW | 4/9/18 |
| Floodplain development permit → CLOMR/LOMR | the county floodplain administrator (44 CFR 60.3) → FEMA (65.12) | any 1% floodplain on the tract; a floodway adds the letters | 1/2/4 · 6/12/18 |
| Section 404 delineation, JD and permit | the Corps of Engineers | a mapped wetland within 100 m | 3/6/12 |
| Endangered Species Act consultation | U.S. Fish and Wildlife Service | critical habitat on the tract | 4/6/12 |
| Air permit | TCEQ Air Permits (30 TAC 116) | a data center's generators (a standard permit) anywhere; a nonattainment area lifts it to NSR for a plant | 2/4/8 · 6/12/18 |
| TxDOT access permit and turn lanes | the TxDOT district | a state highway within 400 m | 2/3/6 |
| Contract, diligence and closing | the parties | always, after the title and the Phase I | 2/3/6 |
| Civil design and construction permits → site work → vertical → energised | the engineer and the building official; the contractor; the utility | always; civil waits on the plat, the zoning, LCRA's permit, TCEQ's plan, the floodplain permit, the 404, the consultation, the access permit and the closing; energising waits on the vertical and the power step | 3/5/8 · 6/9/14 · by program · 1/2/4 |

A land hold is the diligence and the closing only.

## Large loads: the grid, the batch and the county

`platform/etl/largeload.py` works out the step for a load of 75 MW and more
from the facts in `data/ercot/large_load.yaml`. Each fact names the paper it
was read from, the passage on file and the day by which it is to be read
again; past that day it is told with the day it was last read, and
`python3 platform/etl/largeload.py --due 60` lists what comes due.

- **On ERCOT's grid** such loads are studied in batches. The first closed on
  July 24, 2026, so a site with no request on file waits for the next, which
  ERCOT has named for summer 2027. The months are counted from the day of the
  question: the wait for that batch, a study as long as the first one's (8.5
  months as it was planned, 14.5 as it runs now) and sixty days to sign. They
  grow shorter as the batch comes near, and a year longer once it has closed.
- **On another grid** — the Southwest Power Pool's in the Panhandle and
  Northeast Texas, MISO's in Southeast Texas, the western one at El Paso —
  the State's rule on large loads and ERCOT's batches do not apply. The step
  is the utility's own study, on a planning range.
- **Where the record does not settle the grid** the step says why, and the
  utility is asked that first: under two utilities of two grids, under a
  cooperative that operates on both, and where no utility is named.
- **A county's own rules** come before the plat. Austin County has had a
  moratorium on data centers since July 27, 2026; Hood County decides on a
  concept plan after a hearing. They hold outside a city's limits. Another
  county may have orders that nobody has read here, so the readiness read
  asks.

## Two approvals before ground is broken

Both hold for every use but a land hold, and their months are the days their
own rules give, not planning ranges.

- **LCRA's permit** (`platform/etl/lcra.py`). The Highland Lakes Watershed
  Ordinance asks it from 10,000 square feet of impervious cover or an acre
  disturbed: 10 days to find an application complete, 21 or 30 to review it, 30
  more where the plans are revised, six months at most for the applicant's
  answers. It holds in the Lake Travis watershed in Travis County, in the
  Colorado River's watershed in Burnet County and in a portion of Llano County.
  The program draws the first two from TCEQ's watersheds of the lakes; which
  part of Llano County is in stands on LCRA's own map alone, so there, near the
  watershed's line and inside a city the step says "where its ordinance holds".
- **TCEQ's plan** (`platform/etl/edwardsplan.py`). Two weeks until an
  application is taken up, 30 days for comments and to find it complete, 90 to
  review it, 14 to answer each of two letters. The zone is the one at the
  tract's centre, in the eight counties the rule names. In Comal County, outside
  the cities, the plat starts only with TCEQ's word that the application is
  accepted, so the plat's months grow by that wait: half a month, one or two.

Neither is a county's rule, so neither rests on a default. A check holds every
figure to the passage it was read from (`sources/lcra/`, `sources/state/`).

## Scheduling

Each step starts when the last of the steps it waits on finishes; a step
with nothing to wait on starts at month zero. The total in each case is
the longest chain — the critical path — and the expected case is what the
page draws as a bar per step. Where the county's subdivision rules are not
yet encoded in `county_rules.yaml`, the plat step says it rests on a
default and the answer lists it.

## Where it goes

- **The site page** — the Entitlement and permitting timeline card: the
  verdict, the steps with their authority and the three durations, and a
  bar per step on the expected case, the critical path marked.
- **The memo** — section 11 (Restrictions and the county's gates) carries
  the same table after the gates.
- **`GET /api/site/{county}/{apn}/timeline.json?use=&load_mw=&water_afy=`**
  — the steps, the totals, the critical path, the verdict and the words;
  the site payload carries `timeline` on every load.

## What it is not

Planning ranges, not a promise: a council can table a case, a study can
find a fault, a hearing can be protested, a transformer can be a year
late. Each step names the authority whose calendar it is; the
verification workflow asks them, and their answers replace the ranges.
