# Progress

A dated log of milestones, newest first. Statuses per feature are in [FEATURE_MATRIX.md](FEATURE_MATRIX.md).

## 2026-12-18 — notification providers (Phase 5)

- The pipeline passed the repository's whole gate and was pushed (7f794382, cbbf4abc).
- **Notices** checks every saved property and kept search of the workspace and makes a notice only of a change
  two reads observed, and of each change once (D-40). Every notice is kept in the workspace's outbox.
- `notify.py` puts the providers behind one interface: the outbox (the default) sends nothing; the webhook posts
  signed JSON only while its live switch is on, and otherwise records what it would send. Its live use needs the
  operator's authorization (B14); it was tested against a stand-in on this machine only.
- A new additive table, `integ_notices`, in the rollback: nine tables in all.
- Tests: suite 121 of 121; type check clean; property browser check 36 of 36.

## 2026-12-18 — a pipeline and a history for saved properties (Phase 5)

- The saved searches passed the repository's whole gate and were pushed (3bdf826d, 62c39180).
- A saved property moves along the portal's own pipeline stages from its Activity tab; rejecting or closing it
  needs a reason, and each move is kept (D-39). Its history lists the save, each snapshot of its records and each
  move, newest first, each marked as the user's own or another member's: no one is named.
- **Saved properties** lists the workspace's saved properties by stage, the pipeline at a glance.
- A new additive table, `integ_stage_moves`, in the rollback: eight tables in all.
- Tests: suite 119 of 119; type check clean; property browser check 35 of 35.

## 2026-12-18 — saved searches (Phase 5)

- The comparison passed the repository's whole gate and was pushed (cb902619, 76ca4d76).
- Each of the three searches (land for a project, water evidence, supply near a place) can be kept from under its
  results. **Saved searches** runs a kept search again over the records held here and lists the tracts that
  entered or left its matches since it was acknowledged, counting every match, not the first page alone (D-38).
  Nothing is sent, and the times are when the search ran.
- A new additive table, `integ_searches`, in the rollback: seven tables in all.
- Tests: suite 117 of 117; type check clean; property browser check 33 of 33.

## 2026-12-18 — properties side by side (Phase 5)

- The export formats passed the repository's whole gate and were pushed (60480c39, 3b4a7227).
- In the Martin County pilot list, tick two to six tracts and compare them: seventeen facts each, from each
  tract's own workspace, every row naming its basis, the columns in the order ticked. Nothing is totalled or
  ranked (D-37); a tab outside the plan stays restricted, and a fact not held says so.
- Tests: suite 114 of 114; type check clean; property browser check 31 of 31.

## 2026-12-18 — the report as PDF, an Excel workbook and KML (Phase 5)

- The supply search passed the repository's whole gate and was pushed (e2726a97, f6b468fe).
- Three more exports in the Reports tab: the report as PDF (printed from the HTML by the portal's own headless
  browser: fourteen pages for the pilot tract, the oilfield lens included), an Excel workbook (Summary, Instruments,
  Wells, Checklist, and Demand and Feasibility when asked for: 125 instruments, 18 wells and 14 checklist items
  for the pilot), and the places as KML. No party is in any of them, and no workbook cell starts a formula.
- Found by looking at the PDF: the printable report showed the Markdown's emphasis as raw asterisks; it now
  renders bold, italic and code.
- Tests: suite 113 of 113; type check clean; property browser check 30 of 30.

## 2026-12-18 — a water supply search near a place (Phase 4)

- Renovo's tracts in the Minerals tab and the summary's refresh passed the repository's whole gate and were pushed
  (46ee5cc8, 92f4eb69, 0190479b).
- The master plan's own example now runs: "potential water supply properties within 10 miles of this lease for a
  demand of 1 million gallons a day for 90 days". Around a property, a Commission well (by its API number) or a
  point, every tract within the radius, in any county, is listed in a stated order (over a major aquifer, a minor
  one only, or neither; then nearest), each with the water facts at its point, Acre's Readiness Water read for the
  need, the oilfield lens's supply facts for the nearest ten (the drillers' reports filed for oilfield water around
  it, and the district's own rules on oilfield water), the least line and the wells the peak asks for, and the
  questions for the district, a driller and an engineer. For the pilot tract: 85 tracts within 10 miles in two
  counties; 1 MGD for 90 days is 276.2 acre-feet, 1,120.1 acre-feet a year at that rate, 3 wells at 250 gpm.
- In the Water tab: "Supply to investigate near this property". Found by looking: the evidence sat inside the
  table and pushed it wider than the tab; each tract's evidence and questions now follow the table.
- The radius stops at 25 miles (a 50-mile search read 4,049 tracts in 15 counties and took 44 s); the first answer
  after a start waits about twenty seconds on the lens (D-35).
- Tests: suite 112 of 112; type check clean; property browser check 27 of 27; preview browser check 11 of 11.

## 2026-12-18 — Renovo's tracts in the Minerals tab, and links both ways (Phase 6)

- The executive summary passed the repository's whole gate and was pushed (f0bae878).
- With Renovo connected, the Minerals tab now lists Renovo's tracts for the property's survey unit, each with how
  its labels compare, and Renovo's acres, wells, held-by-production reading and opportunity as Renovo reports
  them. Before, the workspace read them and the page showed only whether Renovo answered.
- A tract whose every label agrees gets an "Open in Renovo" link into the Mineral Desk, from `RENOVO_WEB_URL`; a
  conflicting tract gets none. With Renovo's existing "Open in Acre", the products now link both ways (D-34).
- Tests: suite 110 of 110; type check clean; property browser check 26 of 26; the Minerals tab seen in a browser
  with a stand-in Renovo.

## 2026-12-18 — the executive summary

- Verification requests passed the repository's whole gate and were pushed (d1b86e8a).
- [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md) answers the master plan's fifteen closing questions, with the
  file changes and the feature matrix. The feature inventory, the gap analysis and the pilot's page were brought
  up to date; the pilot's checklist step is now verified end to end (the browser tracks an item from it).
- Final runs on the code of d1b86e8a: the preview's browser check 11 passed, 0 failed; the suite and the property
  browser check as recorded for the tenth milestone.

## 2026-12-18 — verification requests (Phase 5)

- Infrastructure near the tract passed the repository's whole gate and was pushed (27de074a).
- Each item of a property's due diligence checklist can be tracked by a workspace: open, requested, received,
  verified, one step at a time and back a step, with a note; it is verified only with the source of its answer.
  The Risks & Verification tab shows each item's state with its next steps, and the report ticks a verified item.
- Nothing is sent from here. Acre's own request flow reads the statewide parcel index, not held here (D-33).
- Tests: suite 107 of 107; type check clean; property browser check 26 of 26.

## 2026-12-18 — infrastructure near the tract (Phase 3)

- Feasibility passed the repository's whole gate and was pushed (e6eb6d16).
- The Infrastructure tab no longer says "read live": it measures from the tract's point against the statewide
  layers the portal holds. For the pilot tract: SH 137 at 0.19 mile, a traffic count station 4.5 miles off (1,980
  vehicles a day in 2025), Stanton Municipal airport 18.1 miles, the nearest rail line 21.4 miles; no wind
  turbine, solar project, dam or restricted bridge within its radius; two electric utilities' territories at the
  point. Each layer's retrieval date is shown. Transmission, substations and pipelines are said to be not held.
- Account properties get the same reading; the report gains the section.
- Tests: suite 106 of 106; type check clean; property browser check 25 of 25.

## 2026-12-18 — development feasibility and financial scenarios (Phase 4)

- The public preview passed the repository's whole gate and was pushed (1ab675c3).
- The Financial tab takes the user's assumptions for up to three scenarios (low, base, high): purchase price or
  price per acre, acquisition, survey and title, well drilling, pumping, storage, pipeline, electrical, roads,
  site work, permitting, contingency, financing, operating costs, revenue, holding period and discount rate. Each
  scenario is worked on both acreage measures, so a price per acre shows what the 13.1-acre difference costs.
- Out come the totals, cost per gross and usable acre, the cost of water per acre-foot, break-even revenue, years
  to recover, return on investment, net present value, internal rate of return and a sensitivity ranking, each
  with its formula; a figure without its inputs says what it needs. The report carries the same section.
- No price or cost comes from the platform. Acre's lot-price bands cover thirteen other counties and residential
  lots, so they were not joined (D-31).
- Tests: suite 105 of 105; type check clean; property browser check 24 of 24.

## 2026-12-18 — the public preview and its website component (Phase 6)

- The coverage explorer passed the repository's whole gate and was pushed (6d7cfe36).
- A public preview, off unless `ACRE_INTEGRATION_PREVIEW` is on. Without a sign-in a visitor can check a tract
  (whether it is held, and what is held for it, as counts and dates), describe a project (how many tracts meet
  it, never which), read the Martin County demonstration in six steps, browse the coverage explorer and request a
  demonstration. The reading of any other tract stays behind the sign-in, and no party is named.
- Each search is counted with its kind, county, outcome and a random token the visitor's browser makes. Requests
  are kept for the operator's workspace (`ACRE_PREVIEW_WORKSPACE`) alone, and nothing is sent; an admin there
  reads search completion and qualified requests.
- Renovo's homepage source is not in the import, so the preview is also a component any site can embed
  ([EMBED.md](EMBED.md)): one script, five components, browsers allowed by `ACRE_PREVIEW_ORIGINS`.
- Found by the browser check: the page scrolled sideways at 400 px, the coverage table widening its grid; fixed.
- Tests: suite 103 of 103; type check clean; preview browser check 11 of 11; property browser check 23 of 23.

## 2026-12-18 — the coverage explorer, and the routes' times (Phases 6 and 7)

- Monitoring and the records desk's write routes passed the repository's whole gate and were pushed (665d6a8f).
- The coverage explorer ("Coverage by county" on the page; `/coverage` and `/coverage/statewide`) says, for each
  of the 254 counties, what this machine holds in seven kinds: parcel maps, mineral data, clerk indexes,
  document images, title research, water evidence and infrastructure data. Each kind is made of parts, and each
  part is counted from a store held here, with its date. Martin is the one county with a clerk index, title
  research and the archive's readings; water evidence is held for all 254; no county has its page images, a
  parcel outline or the statewide parcel index on this machine.
- `platform/integration/timing.py` times the routes against a running portal. The first answer after a start
  takes up to 17.7 seconds (the oilfield lens) while caches are built; repeats take milliseconds.
- Tests: suite 94 of 94; type check clean; browser 23 of 23.

## 2026-12-18 — monitoring of saved properties, and the records desk's write routes (Phases 5 and 7)

- The fourth milestone passed the repository's whole gate and was pushed (73df795a).
- Saving a property now keeps a snapshot of its record facts. The Activity tab, and `GET /saved/{id}/changes`,
  read the property again and list each fact that differs, before and now; a writer acknowledges them, which
  takes a new snapshot. Nothing is sent anywhere, and a snapshot holds no party's name.
- Found while testing: a removed saved property left its snapshot behind, and SQLite gave its id to the next
  saved row, which inherited it. Removing a saved property now removes its snapshots.
- A read-only key could save a records search, set a note or keep a copy request on the existing records desk
  (a finding of the audit). Those three routes now need an admin or analyst; pricing a copy request stays a
  read. The audit's finding is corrected: the archive's by-index route, listed at first, writes nothing.
- Tests: suite 92 of 92; type check clean; browser 22 of 22.

## 2026-12-18 — Acre inside Renovo: the Mineral Desk's Surface & Water tab (Phases 2 and 6)

- The third milestone passed the repository's whole gate and was pushed (6c93c26b).
- Renovo gains `renovo/api/acre_api.py`, mounted at `/api/acre` only with `RENOVO_ACRE_INTEGRATION`, Acre's
  address and a key; its routes call Acre's integration API from the server, so the browser never holds the key.
- The Mineral Desk's tract page gains a "Surface & Water" tab, shown only when that router answers: Acre's
  acreage, water and surface reading of the tract, how Acre matched it, and a link to Acre's property page.
- Acre's property search now takes a county FIPS, so a tract never matches a same-numbered survey elsewhere.
- Tests: suite 87 of 87, including Renovo's router against the real Acre integration API over
  HTTP. Renovo's page itself cannot run here (it needs its PostGIS database).

## 2026-12-18 — project search and the water evidence search (Phase 4)

- The second milestone passed the repository's whole gate and was pushed (649b73c1).
- A project can be described in a sentence ("600 to 700 acres in Martin County for a 1 MGD project"): the
  portal's own parser reads it, every outline the county's inventory draws is held to the acreage by both
  measures (375 considered: 216 met, 81 unresolved, 78 not met), and the answer is
  ordered by a rule it states, each tract with why, the water need read beside the order.
- The water evidence search lists what the records say at each tract's point, narrowed by aquifer, brackish study,
  district and the district's rule (79 Martin outlines over the Edwards-Trinity), and says what it is not.
- Tests: suite 82 of 82; type check clean; browser 21 of 21.

## 2026-12-18 — the lens, outlines, account properties and the 25-tract pilot (Phases 3 and 7)

- The first milestone passed the repository's whole gate and was pushed (feeb9376).
- The Water tab now reads the oilfield water lens at the tract's point, on its own route: supply, demand and
  disposal, 29 dated facts for the pilot tract, kept apart from the Readiness Water score.
- The boundary is drawn wherever the portal has cached the tract's outline; nothing is fetched. None is cached on
  this machine, so the pilot tract still shows its point (tested with a synthetic outline, labelled as one).
- Any account in the large-tract inventory now opens as a property without a dossier: acres, overlays, the water
  read and the lens, wells within a mile of its point, and the documents the archive's links tie to it.
- The 25-tract Martin pilot is chosen by written rules from the records, kept in
  `data/integration/martin_pilot.json` and listed on the page; every category of the mix is covered.
- Tests: suite 78 of 78; type check clean; browser 19 of 19.

## 2026-12-18 — the first working integration (Phases 0–2)

- Branch `feature/renovo-acre-integration` cut from `main` at 5327d2ec, at Ethan's request.
- Audit of Acre, Renovo and the Martin County records, verified against code and data
  ([01-system-audit.md](01-system-audit.md)); feature inventory, gap analysis, architecture and roadmap written.
- `platform/integration/` built: flags, identity and crosswalk, provenance, acreage, water demand,
  entitlements, adapters (county records, land overlays and the Readiness Water read, document links, Renovo
  over HTTP), the twelve-tab workspace, exports, two additive tables, and the router.
- The portal mounts the integration and the `/property` page only with `ACRE_INTEGRATION` on; with it off the
  portal answers as before (checked by starting it both ways).
- The Martin County pilot (Section 70, Block B, Abstract 346) works end to end in a browser: search, open, the
  tabs, the unresolved 630-acre requirement, the lease and its release, a review decision, saving to a project,
  the exports. Fourteen of the twenty steps are verified end to end or tested; the boundary needs an outline;
  surface constraints are partial ([MARTIN_PILOT.md](MARTIN_PILOT.md)).
- Found by looking at the page: five of the pilot's eighteen wells are placed differently by the Commission's map
  and by their drilling permits. They are now shown as disputed, listed as risks and put on the checklist,
  rather than drawn as on the tract.
- Found by the browser check: an account search answered "exact, high" while the property's crosswalk held the
  same account at "overlap, low, in review". The search now answers with the crosswalk's own reading.
- The review queue now reads only the crosswalk (not every workspace), can be asked for one property, and says
  who decided a match and when.
- Tests: integration suite 64 of 64; type check clean; browser check 17 of 17
  ([TEST_RESULTS.md](TEST_RESULTS.md)). The integration suite is in `platform/checks.sh`, and the package is in
  the type check's scope.

## Next

See [RESUME.md](RESUME.md), "Next steps, in order".
