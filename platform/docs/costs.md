# The Development Cost Estimator and the residual land value

> Estimated site basis $30.9M–$77.3M · Maximum land basis about $174M ($411k an acre)

A site that scores well still has a price. `platform/etl/costs.py` gives every
Site Intelligence page a preliminary development budget and works the
economics backward to the most the land can cost. Both print on the page
(the Development budget card) and in the memo (section 14).

## The budget

Every line is a low and a high from `data/costs/assumptions.yaml` — planning
allowances in 2026 dollars for Texas, versioned and editable — applied to the
fields the passes stamped:

| Line | Driven by | Basis |
|---|---|---|
| Land acquisition | the price card's estimate, else assessed land value × 1.3–2.5 | a non-disclosure state; a listing or comp replaces it |
| Closing, title, survey, legal | 2–4% of the land | |
| Open-space rollback | `parcel.rollback_est` | Tax Code 23.55, at today's values |
| Clearing and grubbing | NLCD tree share × developed acres | open, mixed, wooded |
| Grading, cut and fill | 3DEP mean grade × developed acres | flat, gentle, moderate, steep |
| Drainage and detention | developed acres | |
| Access road | distance from the centroid to the nearest mapped public road | a centroid distance, not frontage |
| Driveway and turn lanes | state-highway frontage within 400 m, else county road | a TxDOT access permit |
| Transmission tap | distance to the nearest HV line × $/mile by class | 345 for 150 MW or a 345 kV line, 138, 69 |
| Interconnection allowance | MW of load × the customer share of a bay | the TSP's study sets the real figure |
| Water | a CCN extension allowance, or wells per 300 AF/yr, plus treatment for a plant or data center | the district decides |
| Wastewater | a sewer CCN extension, or on-site treatment by use | |
| Wetland mitigation, Section 7 | a centroid in a mapped wetland; critical habitat | before a delineation |
| Phase I, survey, geotechnical | every site | |
| Engineering, permits, contingency | 15–25% of the hard costs | |

The developed area is a share of the acreage by use (35–50% of a data-center
campus, 45–60% industrial, 55–70% residential). An input the passes did not
measure widens the line — tree cover unmeasured spans open to wooded, grade
unmeasured spans gentle to moderate — and the note says so; a roll with no
land value prices the site work only and the label says the land is not in
it.

## The residual

Required return on cost: value = (1 + margin) × (vertical + site + land), so
the most the land can cost is value ÷ (1 + margin) − vertical − site work.
The programs are the land developer's: a data-center site's value is what an
entitled, powered site sells for per MW ($1.0–2.5M in the assumptions; the
halls are the tenant's, so nothing vertical); an industrial program builds
at 30% coverage of the developed acres and sells at $110–160 a square foot
against $70–100 to build; a residential program finishes 2.5–4 lots an acre
at $70–110k against $35–55k a lot. Value and vertical cost move with the
market together, so the low case pairs the low value with the low vertical,
the high site work and the high margin; the central case takes the
midpoints; the high case the reverse. The page prints the central figure
with the range across the cases and says whether the price card's estimate
sits inside it.

## What it is not

A range from allowances is not a bid, and the page says so beside the
version of the assumptions file it used. A bid replaces a line the moment
the data room holds one; the utility's study replaces the interconnection
allowance; the district's answer replaces the well count. The residual is a
ceiling on the land price under stated assumptions, not an appraisal.
