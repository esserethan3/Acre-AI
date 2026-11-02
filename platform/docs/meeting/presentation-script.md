# Presentation script — six minutes, three parcels, one decision each

For the 2026-09-24 workshop. The longer demos, the agenda and the recovery table are in `runbook.md`; the
answers to expected questions are in `answer-sheet.md` and `hard-questions.md`. Before the room fills, do
the warm-up in `runbook.md` §1 (start the portal, wait for `"parcel_ready":true`, open each parcel once).

Target used throughout: **master-planned residential · 10 MW · 800 acre-ft/yr · 100–600 acres.**

| Time | Click | Say (one or two sentences) | The decision this screen supports | What must be on screen |
|---|---|---|---|---|
| 0:00 | Sign in to workspace *Acre Demo*; type in the search box: **100 to 600 acres in Comal County for a master-planned residential community, outside city limits, water CCN, minimal floodplain** → **Search** | "One sentence becomes a screen of every account in the county." | *Which parcels deserve a look at all?* | the funnel (12,461,694 analysed → Tier 1); first row **Comal 740306006801 · 76 · LIKELY GO** |
| 0:45 | the first row | "Scored for what you asked. Every tile is weighted for a residential community, and the weights are printed." | *Is this one worth pursuing?* | hero **76 LIKELY GO**; "Scored for: master-planned residential … (your search)" |
| 1:30 | scroll to **Water readiness** | "Three kinds of line: a public record with its source and date, our estimate labelled as ours, and a question still to confirm. A well nearby is not a well on the property." | *What would we have to confirm before an offer?* | VERIFIED FACT / ACRE ESTIMATE / REQUIRES CONFIRMATION; Crystal Clear SUD water CCN; Comal Trinity GCD with Edwards Aquifer Authority |
| 2:15 | open `#/site/Comal/740206013027?use=residential&load_mw=10&water_afy=800&acres_min=100&acres_max=600`; **Development readiness** | "All of it floods and two-thirds is regulatory floodway. The engine says pass and shows why. It does not hide the parcel." | *Walk away — and know why.* | **48 LIKELY NO-GO**; 100% in the 1% floodplain; 69% floodway (FEMA NFHL) |
| 3:00 | open `#/site/Kendall/1-0576-0003-0020?use=residential&load_mw=10&water_afy=800&acres_min=100&acres_max=600`; **Water readiness**, then **Investigate** | "No certificated provider, no observation well within two miles, the nearest mapped road two miles off. That is a gap, not evidence about the water, and the page names who can answer each question. What it does know: the district's own rule caps production at 0.7 acre-feet an acre — about 105 a year on this tract against the 800 asked." | *Not yet — find out first, and from whom.* | **54 INVESTIGATE**; Cow Creek GCD's verified 0.7 af/ac cap and the shortfall against 800 af/yr; the unknowns labelled; the research questions with the authority for each |
| 4:00 | **Compare Sites** on each of the three → **Compare sites** | "Same target, same rows, three answers: pursue, pass, investigate." | *Which one gets the next dollar of diligence?* | columns 76 / 48 / 54; "not measured" kept apart from "none mapped" |
| 4:45 | **Comparison memo**; then **Generate Report** on 740306006801; set it to *This workspace only* | "The decision brief. Printable, with the same numbers and the sources." | *What goes to the investment committee?* | the comparison memo (1 GO · 1 INVESTIGATE · 1 NO-GO); the acquisition memo at 76 LIKELY GO |
| 5:30 | **Export GIS** (CSV) on the search page | "What leaves the room carries the same scores and the same target." | *Can our GIS team take this further?* | the CSV row for 740306006801 reads 75.9 / LIKELY GO |
| 6:00 | stop | "It is a screen, not a diligence finding. The memo lists what is still to be asked, and of whom." | | |

**If the portal will not start or a page hangs for more than 30 s:** open the newest folder under
`platform/docs/meeting/fallback/` (its README names the commit it was built from). It holds the three
acquisition memos and the comparison memo as PDF with markdown twins, the Tier 1 CSV and the GeoJSON, and
they open offline. Walk the same six minutes on the PDFs: memo 1 (GO), memo 2 (NO-GO, the floodway),
memo 3 (INVESTIGATE, the unknowns), then the comparison memo. Say that the live page and the pack come from
the same data and code, and give the pack's commit.

**Do not say:** that a score is a feasibility finding, that a CCN is a service commitment, that a groundwater
district, aquifer or Edwards zone at the centroid means water is available or a permit will issue, that the
assessed value is a price, or that the road distance is legal access.
