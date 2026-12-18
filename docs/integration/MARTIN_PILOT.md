# Martin County pilot — Section 70, Block B, Abstract 346

Section 70, Block B, Bauer & Cockrell Survey, Abstract 346, Martin County, Texas. Canonical id
`tx:48317:a346:bB:s70`. Research dossier `data/records/martin/dossiers/sec70-blk-b/`.

## The historical snapshot, checked against the records

Every figure is computed from the records when the workspace is built; none is written into the code. The
dossier's register was made on 2026-10-16; the archive's reconciliation is of 2026-10-21. Both are shown.

| Figure | Snapshot (2026-10-16) | Derived from | Now (2026-10-21) |
|---|---|---|---|
| Mapped acreage | 638.1 ac | the accounts' drawn acres, one outline | same |
| Appraisal acreage | 625.0 ac | 447.91 + 3 × 59.03 on the 2026 roll | same |
| Discrepancy | 13.1 ac (2.1%) | mapped minus appraisal | same |
| Accounts on one outline | 4 | the dossier's accounts, grouped | same |
| Index entries naming the section | 131 | 51 index-book lines + 80 return-log lines | same |
| Distinct instruments | 125 | the register | same |
| Located and read | 23 | the register | 121 of 125 located |
| Checked against scans by an assistant | 4 | the dossier's checks (not human review) | same |
| Wells mapped on the tract | 8 | the dossier's Commission file | 6 agree, 2 disputed |

The four instruments still not located: DR 64 p.118, DR 70 p.162, DR 78 p.23, DR 95 p.493. The located
instruments make 123 citations: 64 resolved, 2 to another county, 57 open (26 not located, 30 in volumes not
read yet, 1 not delivered).

## The twenty steps

"Verified end to end" means the browser check (`platform/integration/browser_check.js`) asserts it on the
running portal; "Tested" means the suite asserts it and the page renders it.

| # | Step | How it is shown | Status |
|---|---|---|---|
| 1 | Search for Abstract 346 | search form; survey match, high | Verified end to end |
| 2 | Open the property | `/property?uid=…`, twelve tabs | Verified end to end |
| 3 | Display its boundary | drawn from the portal's outline cache; none cached here | Requires additional data |
| 4 | Display the appraisal accounts | Ownership tab, four accounts, owner withheld | Tested |
| 5 | Prevent duplicate acreage | one outline counted once; 2,552.4 ac shown as "not used" | Tested |
| 6 | Highlight the discrepancy | 13.1 ac (2.1%) measured, as a risk | Tested |
| 7 | Accounts missing from indexes | -000006: not in the inventory, no document links | Tested |
| 8 | A 630-acre requirement | the requirement form; `unresolved` | Verified end to end |
| 9 | Flag for acreage verification | "verify the acreage by survey"; checklist item | Tested |
| 10 | Surface constraints | overlays at the point; floodplain, wetlands, slope read live | In progress |
| 11 | Groundwater evidence | Readiness Water, then the oilfield lens's 29 dated facts | Verified end to end |
| 12 | Oil and gas wells | Minerals tab and map, placement by map and permit | Verified end to end |
| 13 | Recorded instruments | Title tab, 125 instruments, then and now | Verified end to end |
| 14 | Open documents where authorized | links into the records desk (team access) | Verified end to end |
| 15 | 1948 lease and 1958 release | the release's own citation, unverified | Verified end to end |
| 16 | Unresolved references | open citations by status; the four not located | Tested |
| 17 | Index coverage gaps | the dossier's search limits by years | Tested |
| 18 | Due diligence checklist | fourteen items with reasons, each tracked to verified | Verified end to end |
| 19 | Save to a project | Save to a project; stored with requirement and demand | Verified end to end |
| 20 | Export a report | Markdown, HTML, PDF, workbook, instruments CSV, GeoJSON, KML | Verified end to end |

Step 14 opened the 1948 lease in the records desk from the Title tab's link in a signed-in browser. The first
document opened after a portal start took 98 seconds (the archive's text index is built on first use); later
opens took under a second. Whether the archive's pages may be shown to customers is an open question
([DATA_RIGHTS.md](DATA_RIGHTS.md)).

## What the pilot does not claim

- It never calls the tract a confirmed 630-acre match: the mapped acreage meets 630 and the roll does not.
- It does not determine mineral ownership, current ownership, lease status or held-by-production status.
- It does not say water is available, a yield, a production right or a permit.
- It does not treat the assistant's checks against scans as a person's review.

## Demonstrating it

Start the portal with the integration on ([RESUME.md](RESUME.md)), sign in, open
`/property?uid=tx:48317:a346:bB:s70&min_acres=630&demand=1&unit=mgd&days=90&yield_gpm=250`, then walk the tabs
in order: Overview (acreage and the unresolved requirement), Surface, Water, Minerals (the disputed wells in their
own colour), Ownership, Title (the lease and its release, open citations, search limits), Infrastructure,
Financial (a scenario of your own), Risks (confirm or reject a match; track a checklist item), and Reports. Save
it to a project from the header and watch it from the Activity tab. The full walk, with the pilot list, the
project search, the coverage explorer and the public preview, is section 13 of
[EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md).

## The 25 tracts

`data/integration/martin_pilot.json` holds the 25, chosen by the rules in `platform/integration/pilot.py` from
the records: the researched tract first; its three nearest neighbours by centroid; the three outlines carrying
the most accounts; the three largest drawn-against-roll disagreements of 100 roll acres or more; three tracts no
document is linked to; three linked only as candidates; the two with the most Commission wells within a mile and
the one with the fewest; three over two major aquifers; then surface constraints (University Lands, a public
water capture zone, outlines in several pieces). The suite holds the file to what the rules give today
(`python3 platform/integration/pilot.py --write` rebuilds it).

Every category the master plan names is covered: researched 1, adjoining 3 (by centroid; adjacency itself needs
outlines), overlapping accounts 5, conflicting acreage 6, incomplete title 3, incomplete match 3, mineral activity
25 (every Martin tract has wells within a mile), water questions 4, surface constraints 9. Each of the 24 tracts
without a dossier opens as an account property: the inventory's acres, the overlays, the water read and the lens
at its point, the wells within a mile (never called on the tract), and the documents the archive's links tie to
its accounts, with the link status of each and no party field.

