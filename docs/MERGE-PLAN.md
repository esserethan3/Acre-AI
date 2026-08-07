# Merge plan — two Acre-AI branches into one system

You have two independent builds of the **same** product ("rank Texas land
acquisition opportunities"), on two branches, neither on `main`. This is the plan
to make them one. Read it, then pick the direction — nothing here is executed yet.

- **Branch E** — `claude/real-estate-scoring-platform-ncahlg` — the **engine** (this session).
- **Branch P** — `claude/organize-project-code-whiaoh` — the **platform** (other sessions).

They even target the same region: Branch P's own scoring doc says "Hill Country
land-acquisition model." So this is genuine duplication, not two different products.

---

## 1. What each branch actually is

**Branch E — the scoring brain + real data**
- Gate-then-score: hard gates (water permit, floodplain-dominant, legal access, county
  rules) run before any number.
- Six weighted sub-scores (water, physical, entitlement, financial, location, acquisition),
  strategy profiles, **confidence bands**, and a **conduct quarantine** for distress signals.
- Deep county ordinance research (`county_rules.yaml`, 13 counties, provenance + TTLs).
- Live connectors: FEMA flood (verified layer), USGS 3DEP slope, TCEQ water CCN, OSRM
  drive-time, Census school district, FCC broadband, county CAD.
- Live drought feeds (EAA / BSEACD), a backtest/regression harness, the Kingsland scan.
- **1.2M parcels actually loaded** via `txgio_pull.py` (14 counties, in `cad_local/`).
- Weakness: **no database, no map, no ETL** — JSON files + static HTML.

**Branch P — the product body + infrastructure**
- **PostGIS** spatial DB + schema (parcels, ownership, flood, infrastructure, distress,
  scores, refresh log) + Docker stack.
- **MapLibre web map** dashboard (filters, stats, parcel popups).
- ETL framework (`load_parcels.py`: GeoJSON → PostGIS).
- Connectors: FEMA flood (point-in-zone), **Census ACS growth**, **GLO oil/gas + mineral**.
- Source-agnostic CSV scorer (Regrid **or** StratMap, case-insensitive columns), with
  **"lens" profiles** (balanced/subdivide/landbank/flip) and size-band ranking.
- StratMap reader (`stratmap_to_csv.py`, geopandas), architecture + source-catalog docs.
- Weakness: **shallow scoring** (5 simple components), **no real data loaded**, no gates,
  no water/ordinance logic, no confidence.

---

## 2. Overlap — capabilities BOTH built (pick one each)

| Capability | Branch E | Branch P | Keep |
|---|---|---|---|
| StratMap free parcel reader | `txgio_pull.py` (fiona → JSON, loads 14 counties) | `stratmap_to_csv.py` (geopandas → CSV) | **E's**, retarget its output to PostGIS |
| FEMA flood | box-sampled **fraction**, layer verified | **point**-in-zone, layer "⚠️ verify" | **E's** (richer + verified) |
| Parcel scorer | 6 sub-scores + gates + bands | 5 components + lenses + size bands | **E's** core; adopt P's *lens UX* + size-band ranking |
| Owner / acquisition signal | acquisition sub-score + conduct | "motivation" component | **E's** (has the conduct guardrail) |

Net: **~40% of Branch P duplicates Branch E** — and E's versions are deeper or verified.

---

## 3. Complementary — the 60% that should combine

**Take from Branch P (fills real gaps in E):**
- PostGIS database + schema — the **system of record** E never had (I flagged this exact
  gap in `ENGINE.md`: "needs PostGIS/DuckDB, not JSON files").
- MapLibre **web map** — the UI E never had.
- **Docker** stack + ETL framework + weekly-refresh scaffolding.
- **Census growth** connector — E has none.
- **GLO oil/gas + mineral** connector — this is the Atascosa mineral gate E listed as TODO.
- **"Lens" product framing** + source-agnostic column matching — cleaner UX than E's
  per-county CAD configs.
- Architecture + source-catalog docs.

**Keep from Branch E (the moat P lacks):**
- Gate-then-score + the actual gates.
- Water/drought depth (feeds, CCN, GCD logic), slope, waterfront, entitlement (ordinances),
  financial yield solver, confidence bands, conduct quarantine.
- `county_rules.yaml` ordinance research.
- 1.2M loaded parcels, live feeds, backtest harness, Kingsland proof.

---

## 4. Conflicts to reconcile (real decisions)

1. **Two scoring models.** E = 6 sub-scores + gates + confidence. P = 5 components + lenses.
   *Resolution:* E's engine is the scorer. P's 5 components map onto E's six
   (motivation→acquisition, growth→location, developability→physical, price→financial,
   flood→physical) — P simply **lacks water + entitlement**, which are E's best parts. P's
   **lenses become presets over E's strategy profiles** (same idea, nicer names). Keep P's
   **size-band ranking** as an output option.
2. **System of record.** JSON files (E) vs PostGIS (P). *Resolution:* **PostGIS wins.**
   `cad_local/*.json` becomes a load step into the `parcels` table.
3. **Geometry / SRID.** E centroids are EPSG:4326; P's SQL mixes 4269 and 4326.
   *Resolution:* standardize on **4326** end-to-end.
4. **Two READMEs / doc sets / `.gitignore` / `.env`.** *Resolution:* one README, merge docs
   under `docs/`, union the ignores.
5. **Region scope.** E is Hill-Country-deep; P is statewide-shallow. *Resolution:* keep E's
   depth where it exists, P's statewide reach where E is provisional — this is the
   coverage-vs-depth tradeoff from the statewide plan, now unified.

---

## 5. Target architecture (one system)

```
connectors/ (deduped union: FEMA, slope, CCN, OSRM, school, broadband,
             Census growth, GLO mineral, drought feeds)
        │  each returns provenance + confidence
        ▼
PostGIS  ← system of record: parcels + enrichments + scores
        ▲                                   │
        │ txgio_pull → load                 │ engine reads parcels, writes scores
   (1.2M parcels)                           ▼
                                    landscore engine (gates + 6 sub-scores + bands + conduct)
                                            │
                                            ▼
                                    MapLibre web map  ← reads scored parcels
```

---

## 6. Migration sequence (phased, low-risk, reversible)

> **Status: Phases 0–4 done** (on `claude/real-estate-scoring-platform-ncahlg`).
> Phase 5 (unify docs, PR to `main`, retire the feature branches) is what's left.

- **Phase 0 — Integration branch.** Cut `claude/merge-engine-platform` off Branch E. Bring
  Branch P's files in under non-colliding paths (`platform/`, `connectors/`, `db/`). Nothing
  overwrites E yet. Commit. *(Both originals stay intact on their branches.)*
- **Phase 1 — Stand up the datastore.** Bring up P's PostGIS + schema (SRID → 4326). Write
  `load_cad_local.py`: `cad_local/*.json` → `parcels` table. Verify counts (1.2M).
- **Phase 2 — Engine → DB.** Point `score_parcel` / the batch scorer to read parcels from
  PostGIS and write results to `opportunity_scores`. Retire the JSON round-trips.
- **Phase 3 — Map on real data.** Wire P's MapLibre map to the scored parcels (an API view or
  a GeoJSON export from PostGIS). Replace P's sample dots with real scored parcels.
- **Phase 4 — Dedupe + absorb.** Drop P's duplicate StratMap reader + FEMA connector. Add P's
  **Census growth** and **GLO mineral** as new E connectors (mineral becomes the Atascosa
  gate). Map P's lenses → E strategy profiles.
- **Phase 5 — Unify docs + main.** One README, merged `docs/`, one `.env.example`. Backtest
  green. Open a PR to `main`. Delete the two feature branches after merge.

---

## 7. What gets dropped (honestly)

Done in Phase 4, after reading each file rather than deleting on sight:

- `stratmap_to_csv.py`, `fema_flood.py`, `census_acs.py`, `enrich_parcels.py` — duplicates of
  `txgio_pull.py` / the engine's connectors. Removed.
- `score_parcels.py` — the competing 5-component scorer. Removed (see decision 2).
- `data/sql/01_schema.sql`, `02_scoring.sql`, `data/etl/load_parcels.py` — the old
  `geoid`/EPSG:4269 schema and its loader, superseded by `db/schema.sql` + `etl/`. Removed.
- `03_sample_data.sql`, `index.sample.html` — sample dots (removed in Phase 3).

**Kept, because they are not duplicates** — both solve the problem that the bulk pass cannot
make a network call per parcel, so they moved to `platform/bulk/` rather than being deleted:

- `enrich_batch.py` → `bulk/census_growth_batch.py` — a whole county's Census enrichment in
  ~4 calls plus a local tract join, instead of one call per parcel.
- `glo_energy.py` → `bulk/glo_energy_bulk.py` — whole-layer GLO lease downloads. The engine's
  new `GloMineralConnector` answers the per-parcel question; this one pre-computes an overlay.

## 8. Decisions

**Resolved in Phase 4:**

2. ~~**Quick scorer**~~ — **resolved by building a better version of it.** Phase 3 gave the
   *real* engine a no-database path (`export_scored.py --from-cad`), so the "quick mode" need
   is met with gates, confidence bands, and provenance instead of a second 5-component model.
   P's `score_parcels.py` was therefore deleted rather than kept: two scorers in one repo
   eventually score the same parcel twice and disagree.
3. ~~**Lens vs strategy names**~~ — **both.** The engine's key stays the identifier everywhere
   (files, DB rows, CLI); friendly labels (Subdivide / Land bank / Recreational / Ag split) are
   display-only, in `export_scored.STRATEGY_LABELS`. One vocabulary in the data, readable names
   in the UI.

**Still needed from you:**

1. **Map hosting:** local Docker only, or also a deployable/shareable version later?
4. **StagTech repo:** the transcript cloned `StagTechSolutions/texas-land-acquisition-gis-mvp`
   on your PC. Is that dead now that Acre-AI is home, or does it need to stay in sync?

## 9. Effort, honest

Phases 0–3 (datastore + engine-on-DB + map on real data) is the real lift — a few focused
sessions. Phases 4–5 (dedupe, absorb connectors, docs, main) are cleanup. Nothing here is
research or invention — it's plumbing two proven halves together. Low technical risk; the
only hard calls are the four decisions above.
