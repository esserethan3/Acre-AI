# Texas statewide large-tract screen (2026-10-08)

The durable record of the statewide develop-and-sell-lots screen. Method, counts,
results and limitations are in `docs/statewide-develop-lots-screen-2026-10-08.md`.
Everything here is public-source or derived (TxGIO StratMap 2026, FEMA NFHL, USGS
3DEP, PUC CCN, USDA SSURGO, TWDB, TxDOT, Census LODES); none of it is a Regrid value
and none of it is an owner name.

| File | What it is |
|---|---|
| `prescore.csv.gz` | Every tract at 500+ acquisition acres outside Burnet (80,276): its score on the local inputs (`score_now`), its best case for the slow inputs (`score_best`), the gates, and the components. The shortlist was cut from `score_best`. |
| `scores_shortlist.jsonl.gz` | The 1,214 shortlisted tracts at 500+ acquisition acres, measured and scored: the full `strategyscore.develop_lots` payload for each (score, heuristic range, gates, components with evidence, lot test, next steps). |
| `outline_measure/<apn>.json` | Each example candidate measured on its own boundary (`platform/portal/geometry.py`): net developable, floodway, 1% floodplain, slope at 10 m, pipelines, frontage. |
| `../inventory/statewide_large_tracts.csv.gz` | Every tract with an account number that reaches 500 acres by its recorded acres or its outline, with acquisition, legal and polygon acreage. It was built anew on 2026-12-28: 87,054 tracts, where this screen read 92,026 (`platform/docs/large-tracts.md` says what was wrong with those). |

The county files these were computed from (`cad_local/<County>.json`, large tracts
only) are gitignored. `platform/bulk/large_tracts.py` and
`platform/bulk/statewide_screen.py` rebuild them, from the State's files of today
and with the list's faults mended, so not to the same counts.
