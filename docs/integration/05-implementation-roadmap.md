# 05 — Implementation roadmap

The order of work and what each step depends on. Statuses live in [MASTER_PLAN.md](MASTER_PLAN.md) and
[FEATURE_MATRIX.md](FEATURE_MATRIX.md); this file is the sequence.

## Done (2026-12-18)

1. Audit, inventory, gaps, architecture (this folder).
2. The integration package: flags, identity and crosswalk, provenance, acreage, water demand, entitlements,
   the four adapters, the workspace, the exports, the store, the router.
3. The portal mount behind `ACRE_INTEGRATION`, and the `/property` page.
4. The Martin pilot end to end, with the suite and the browser check.
5. The oilfield water lens in the Water tab, on its own route.
6. Outlines read from the portal's cache (none cached here).
7. Account properties without a dossier, and the 25-tract pilot chosen by rule (suite 78, browser 19).
8. Project search in a sentence and the water evidence search (suite 82, browser 21).
9. Renovo's `/api/acre` router and the Mineral Desk's Surface & Water tab (suite 87).
10. Monitoring of saved properties: a snapshot at save, observed changes on request, nothing sent (suite 91,
    browser 22).
11. The records desk's three write routes need a writer (suite 92).
12. The coverage explorer: 254 counties, seven kinds each, counted from the stores held here.
13. The public preview (check, find, the demonstration, coverage, a request), its analytics, and the component to
    embed on a website (suite 103, preview check 11).
14. Feasibility: the user's low, base and high scenarios through stated formulas, in the Financial tab and the
    report (suite 105, browser 24).
15. Infrastructure near the tract from the held statewide layers, in the tab and the report (suite 106, browser 25).
16. Verification requests: checklist items tracked to verified, with their sources (suite 107, browser 26).
17. Renovo's tracts in the Minerals tab, and links between the products both ways (suite 110).
18. A water supply search around a property, a well or a point, sized to a demand (suite 112, browser 27).
19. The report as PDF, an Excel workbook and KML (suite 113, browser 30).
20. Properties side by side from the pilot list, no combined score (suite 114, browser 31).
21. Saved searches, checked again for the tracts that entered or left (suite 117, browser 33).
22. A pipeline of the portal's own stages for saved properties, and each one's history (suite 119, browser 35).
23. Notices from observed changes in an outbox, and a webhook only when live (suite 121, browser 36).

## Next, in order

1. **The Mineral Desk tab in a browser,** against a running Renovo with its database.
2. **Records-desk plan checks.** Plan checks on the existing records and archive routes, and withholding party
   names there for keys; with tests of their own (the role checks on its write routes are done). Touches
   existing behaviour, so it is a change of its own with its own review.
3. **Project search across Renovo's tracts**, when Renovo runs. Scoring stays unchanged and explainable.
4. **Deployment.** Production checklist, monitoring and sign-off; nothing is deployed without authorization.

## External dependencies

- A running Renovo (PostGIS 16/3.4, its database, schema 046 and 058, its loaders) — for every Renovo feature.
- Parcel outlines (TxGIO StratMap) — for the boundary, assembly and adjacency.
- The statewide parcel index — for statewide search and scale tests.
- Decisions on the archive's licence and on Renovo's exposure — for customer access.
