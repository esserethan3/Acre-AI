# The Entitlement and Permitting Timeline Engine

`platform/etl/timeline.py` reads a site's facts and the program asked of it
and writes the development sequence: every step with the authority that
decides it, what it waits on, and three durations — **best, expected,
difficult** — with the basis in words. The steps form a dependency graph;
the engine schedules them by earliest start and reads the critical path,
so the answer is one line — "energised and in service in about 56 months
in the expected case (best 31, difficult 88); the long pole is ERCOT
large-load interconnection (150 MW) and the TSP's studies → new substation
or bay, and the line tap" — and a table.

## The steps, and what turns each one on

| Step | Authority | When it appears | Best / expected / difficult |
|---|---|---|---|
| Title commitment and survey · Phase I ESA · geotechnical | a title company, an environmental consultant, a geotechnical engineer | always, in parallel from day one | 1–3 · 1–3 · 1–3 |
| Rezoning or specific use permit; site plan | the city's P&Z and council (LGC 211) | inside a city; a stamped zoning code means a rezoning, none means a confirmation on a default basis | 3/5/9 · 2/4/8 |
| Subdivision plat | the city (LGC 212, the 30-day clock), the city and the county under their ETJ agreement (212.007), or commissioners court (232) | always; the ETJ version adds a development agreement (212.172) | 2/3/6 · 3/5/9 · 2/4/8 |
| Water will-serve · groundwater operating permit · test well · a surface or reuse contract | the CCN holder · the district's board · a hydrogeologist · a river authority or city (TCEQ ch. 297) | the target asks for water: the CCN holder when one covers the tract, else the district (with a test well beside it), else a test well alone; a large data center adds the contract | 1/3/6 · 3/6/12 · 2/3/5 · 6/12/24 |
| Sewer will-serve · TPDES permit · OSSF permits | the sewer CCN holder · TCEQ Water Quality (30 TAC 305) · the county as TCEQ's agent (ch. 285) | a sewer CCN; else an on-site plant for a data center or industrial program; else septic | 1/3/6 · 9/15/30 · 1/2/4 |
| ERCOT large-load interconnection and the TSP's studies → new substation or bay → a line extension | the utility and ERCOT; the PUC for a new line's CCN (PURA 37.056) | 75 MW and above; the line when the nearest HV line is over 3 miles off; a verified utility answer's in-service date is read into the step | 12/24/36 · 18/30/48 · 18/30/48 |
| Electric service request | the utility | under 75 MW | 4/9/18 |
| Floodplain development permit → CLOMR/LOMR | the county floodplain administrator (44 CFR 60.3) → FEMA (65.12) | any 1% floodplain on the tract; a floodway adds the letters | 1/2/4 · 6/12/18 |
| Section 404 delineation, JD and permit | the Corps of Engineers | a mapped wetland within 100 m | 3/6/12 |
| Endangered Species Act consultation | U.S. Fish and Wildlife Service | critical habitat on the tract | 4/6/12 |
| Air permit | TCEQ Air Permits (30 TAC 116) | a data center's generators (a standard permit) anywhere; a nonattainment area lifts it to NSR for a plant | 2/4/8 · 6/12/18 |
| TxDOT access permit and turn lanes | the TxDOT district | a state highway within 400 m | 2/3/6 |
| Contract, diligence and closing | the parties | always, after the title and the Phase I | 2/3/6 |
| Civil design and construction permits → site work → vertical → energised | the engineer and the building official; the contractor; the utility | always; civil waits on the plat, the zoning, the floodplain permit, the 404, the consultation, the access permit and the closing; energising waits on the vertical and the power step | 3/5/8 · 6/9/14 · by program · 1/2/4 |

A land hold is the diligence and the closing only.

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
