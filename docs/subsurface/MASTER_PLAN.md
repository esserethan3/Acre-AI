# Renovo Subsurface — master plan

Powered by Acre AI. A working, scientifically honest subsurface viewer and research engine for Texas oil and gas
wells, starting with the Permian Basin and Martin County's Section 70, Block B, Abstract 346.

## Principles

- Every figure comes from a record, with its basis; what is missing is said to be missing.
- Every well carries a geometry class (A surveyed, B approximate, C limited, D planned) and is drawn by it.
- Measurements use the true geometry; vertical exaggeration changes only the drawing.
- No survey station, formation depth, production figure or ownership interest is invented.
- Operator, lease and well names are never stored or shown; Commission numbers may be, where held.
- The module is off unless `ACRE_SUBSURFACE` is on; Acre and Renovo behave as before without it.

## Phases and where each stands

| Phase | Content | State |
|---|---|---|
| 0 | baseline, audit, plan | done (REPOSITORY_AUDIT.md) |
| 1 | identity, classes, minimum curvature, frames, adapters, API contract | done, tested |
| 2 | 3D viewer, inspector, layers, the Martin demonstration | done, browser-tested |
| 3 | surveys and completions | done: a person's upload, checks, four-eyes review, class A; perforations, casing, frac |
| 4 | formations: crosswalk, picks, surfaces, cross-validation, sections, measurements | done |
| 5 | production and operators | done: months, figures, four fits, allocation (modelled), groups, type curves, P-5 |
| 6 | minerals and land | survey polygon, acreage, footage under, P-16 tracts, county research link |
| 7 | water | completion water, intensity, planned demand, drillers' reports in 3D |
| 8 | screener, sentence-to-filters, stories | done; activity articles and economics next |
| 9 | navigation, entitlement by plan, sharing, saved views, reports, exports | done (browser-local saves) |
| 10 | validation, performance figures, deployment | suite and browser check; see TEST_RESULTS.md |

## Next, in order

1. Pushed 2026-12-21 at 24963afd, the water branch merged in and every check passing. Next: Ethan's go-ahead for a
   pull request into main, and its merge after CI.
2. A scheduler to run `operators.py --build` and `notices.py --db` after each store refresh: both exist and are
   tested; none is set up, which is a deployment decision.
3. Infrastructure scored in the alerts' priority once a source is agreed: the Commission's pipelines nearest the
   supply and the supply's district are named beside each alert now, and neither is scored.
4. Lease and unit boundaries for the corridors, and leases and units in 3D, once the county research resumes and
   maps instruments.
5. Glossy depth-converted maps are out of reach without logs; the filed-top maps stand.
6. Another place's groundwater extract and production months, built from the held tables by
   `groundwater.py` and `prodmonthly.py`, when a second property is demonstrated.
