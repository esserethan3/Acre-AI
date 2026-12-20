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
| 3 | surveys and completions | engine ready; stations blocked (BLOCKERS.md); perforations, casing, frac in |
| 4 | formations: crosswalk, picks, surfaces, cross-validation, sections, measurements | done |
| 5 | production and operators | done: months, figures, four fits, allocation (modelled), groups, type curves, P-5 |
| 6 | minerals and land | survey polygon, acreage, footage under, P-16 tracts, county research link |
| 7 | water | completion water, intensity, planned demand, drillers' reports in 3D |
| 8 | screener, sentence-to-filters, stories | done; activity articles and economics next |
| 9 | navigation, entitlement by plan, sharing, saved views, reports, exports | done (browser-local saves) |
| 10 | validation, performance figures, deployment | suite and browser check; see TEST_RESULTS.md |

## Next, in order

1. Survey stations by a person's upload (a review queue), since automated retrieval is barred.
2. Basin-scale tiles for counties at a time (aggregated draw, level of detail).
3. Activity articles from the store's new permits and completions, held for review, never published.
4. Economics scenarios on the fitted curves, every input stated, never called verified.
5. Formation thickness and structure contours; leases and units from the county research.
