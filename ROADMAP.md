# Roadmap — from engine to sellable product

**The honest state of the build.** The scoring brain is done and the data problem
that dominated this roadmap is largely solved: nine connectors are live, and
`txgio_pull.py` loads any Texas county's parcels for free — 1.2M across 14
counties today. The engine reads them from PostGIS, scores them, and puts them on
a map (`platform/`).

**What now limits the product is not connectors. It is county specs.** Only Travis
and Comal score against verified ordinance rules; the other twelve fall back to
statutory floors and carry ±40-point bands. That is the gap between a screening
tool and something you can bid off — and closing it is research, not engineering:
`docs/gap-closure-protocol.md`.

Work the list top-down. "Done =" is the acceptance test for each item.

---

## The product pivot — from rules engine to deal-flow engine

The buyer insight (2026-08-26, from the operator): sophisticated land buyers
already know the rules. The rules engine is not the product — it is the FILTER
that makes a cheap-land screen trustworthy. What they pay for is deal flow:
the best dirt in the high-value areas at the low prices, found before they
found it. Phases:

1. **Assessed-value mispricing screen — SHIPPED** (`platform/bulk/value_screen.py`).
   Size-banded, neighborhood-normalized $/acre vs local comps; targets = cheap
   parcels in a county's top-value areas. What makes it non-garbage is the
   engine: legal-description confessions (UNDERWATER, RESERVE, EASEMENT — 33k+
   excluded across the footprint), ag-schedule artifacts, public owners, token
   values, and yield/basis-per-lot from the verified county floors. First run:
   ~6,400 leads across 13 counties. Assessed is not asking — every output says
   "lead, not price."
2. **Real asking prices.** Licensed listing feeds (MLS/IDX where a broker
   relationship exists; Land.com-class feeds by license, never scraping against
   terms) joined to the same parcels: listed-below-entitled-value becomes a
   live signal instead of an assessment inference. Expired/withdrawn listings
   feed acquisition scoring (already a field).
3. **Path-of-growth targeting.** The leading indicators the spec already
   catalogues: the Comal septic-permit archive (parcel-level construction
   signal, months ahead of CAD improvements), new plat filings from
   commissioners-court agendas, CCN expansion applications, TxDOT lettings.
   Score AREAS by momentum; cross the momentum surface with the mispricing
   screen so "cheap in a place about to be expensive" outranks "cheap in a
   place that stays cheap."
4. **Calibration against outcomes.** Deed-transfer prices (county clerk, by
   records access) on parcels the screen flagged vs didn't: did flagged
   parcels transact above their assessed basis? That turns the screen from a
   heuristic into a measured instrument — same band-coverage discipline as the
   scoring engine.

## The current top of the list

1. **Verify county ordinance specs** — Llano and Burnet first (Highland Lakes,
   where the Kingsland shortlist already lives), then the remaining ten.
   *Done =* `recompute_readiness` returns ready, so the county scores on its real
   rules and its bands tighten.
   **2026-08-26: substantially done by document research — 11 of 14 counties
   derive ready** (was 2), including Llano, which was never in the spec at all.
   Every governing PDF is archived under `sources/<county>/`, every fact carries
   a section-cited provenance block, and `research_log.csv` records the pass.
   **Update, later that day:** the boundary polygons are pulled and wired
   (`data/overlays/`, `landoverlay.py`, per-parcel via `OverlayConnector`),
   two more district feeds are live (Cow Creek, Blanco-Pedernales — 5 of 13),
   yield math now separates density divisors and averages from stated lot
   minimums, and the LEGAL_DESC enrichment pipeline is built
   (`platform/etl/enrich_legal.py`). Everything still needing a human is
   consolidated in **`docs/operator-actions.md`**: the Blanco call, the
   HTGCD/Medina browser re-verify, the Travis interpretation email, and the
   broker calibration packet.
2. **Calibration** — a broker's 0–100 read on parcels the engine has scored, so
   `landbacktest.py` can report band coverage and mean error. Without this the
   engine is self-consistent but unvalidated. *Those calls are yours.*
3. **Privately severed minerals** (county clerk) — the GLO connector covers only
   state-owned mineral interests, so a "no lease" result is not "minerals clear."
   *Adjacent and cheaper:* RRC production data would say whether a lease is
   actually producing rather than merely recorded, and joins to the GLO well
   inventory on the API number. Endpoints and field names are noted — untested —
   in `platform/docs/texas-data-sources.md` §5.
4. **Precompute a mineral + flood overlay** so the *bulk* pass can use them.
   Per-parcel connector calls cannot run at 1.2M scale; `platform/bulk/` holds
   the county-scale tools for exactly this.

---

## Phase 0 — Product front door  ✅ done
- [x] Connector layer (`landingest.py`): typed field targets, per-field provenance
  and confidence, unknown-stays-None discipline, a declared backlog of real sources.
- [x] `score_parcel.py`: score one parcel from a JSON file; human + `--json` output;
  `--strategy all`; loud failure on unknown fields.

## Phase 1 — Wire the feeds that are free, public, and gate live decisions
1. **Drought / critical-period feeds** (`landfeeds.py`, live-overlay layer). Live
   readings merge onto the spec in memory via `feed_state.json`; the curated YAML
   stays pristine. Poll: `python3 landfeeds.py --write`.
   - [x] **EAA CPM** (`eaa_cpm_v1`) — LIVE. San Antonio pool stage from the
     current-reduction widget; refreshes all 5 EAA counties. Lifted Comal water
     confidence 0.45 → 0.72.
   - [ ] **HTGCD** (`htgcd_drought_v1`) — parser built and fixture-tested, but the
     whole site sits behind a SiteGround captcha on every path (HTML *and* wp-json),
     and headless egress is blocked in this environment. Legitimate routes attempted
     (real browser, WordPress REST); defeating the captcha is out of bounds. Resolution
     is an official HTGCD data endpoint if one exists, running the poller from an
     environment with normal browser egress, or manual/phone entry (the verified value
     is already EMERGENCY). The connector reports blocked and keeps that value.
   - [x] **BSEACD** (`bseacd_drought_v1`) — LIVE. Reads the definitive stage sentence
     from the drought-status page (a per-parser URL override, since the homepage only
     reveals the stage via JS). Currently Stage 3 Exceptional Drought — lifts Travis
     water confidence and correctly caps its water sub-score to 40. Touches Travis + Hays.
   - [x] **CTGCD, Cow Creek, BPGCD** — LIVE (parsers registered alongside EAA/BSEACD;
     5 of 13 district feeds now poll).
   - [ ] The rest, re-probed 2026-08-26 and honestly stuck: bcragd.org and
     medinagwcd.org sit behind the JS challenge wall (defeating it is out of
     bounds); comaltrinitygcd.org, guadalupecountygcd.org and
     hillcountryuwcd.org don't answer from this egress; swtcgcd.org 302s to an
     empty body; evergreenuwcd.org now serves real HTML but publishes NO
     drought status anywhere on the site — nothing to poll. Cure for all of
     them: official endpoints, an operator-machine poll, or dated manual
     entries. The verified spec values keep governing meanwhile (the notes in
     county_rules.yaml carry the details).
2. **FEMA NFHL** connector → `parcel.sfha_fraction`. **LIVE** (`landingest.py`).
   From a point + acreage it queries flood-hazard layer 28 over a parcel-sized box
   and grid-samples the Special Flood Hazard Area polygons; a Guadalupe-River test
   parcel returns ~0.49, dropping its physical sub-score as it should. *Upgrade path:*
   replace the box estimate with an exact polygon clip once the CAD connector (item 5)
   supplies real parcel geometry. *Source:* FEMA National Flood Hazard Layer ArcGIS REST.
3. **PUC/TCEQ water CCN service areas** → `parcel.water_strategy`. **LIVE**
   (`landingest.py`). Point-in-CCN against the statewide PUC CCN layer (hosted by
   TWDB). Asymmetric by design: a hit sets `public_water_ccn`; a miss fills nothing
   (a city can serve its own limits without a CCN). A New Braunfels parcel resolves
   to CITY OF NEW BRAUNFELS CCN #10677 — water sub-score 50→85 and yield unlocks
   Comal's 1.0-ac public-water tier instead of the 5.01-ac well tier.
   *Source:* PUC CCN Water (TWDB ArcGIS).
4. **Drive-time routing** → real `location.isochrone_minutes`. **LIVE**
   (`landingest.py`). One OSRM table call routes the parcel to all 15 job centers,
   bypassing the haversine estimator. A Wimberley parcel went 60.4 (conf 0.62) →
   71.5 (conf 0.78) — the estimator was *underrating* it by 11 points. *Production
   note:* runs against the public OSRM demo server; point `OsrmDriveTimeConnector.BASE`
   at a self-hosted OSRM for real volume (one line).
   - **School quality wired** (`SchoolRatingConnector`): the parcel's district comes live
     from the Census school-district boundary layer; the A–F grade comes from a local
     `tea_ratings.json` (TEA ratings have no clean API and are litigated, so it's a one-time
     public lookup you drop in). Populating it lifts the location sub-score off its
     no-school 0.78 confidence cap — verified on Wimberley ISD (B) → location conf 0.78→0.88.
   - **Broadband wired** (`BroadbandConnector`): the parcel's census block is resolved live
     and keylessly (FCC geo); 100/20 availability comes from a local `broadband_local.json`
     (FCC availability is behind a key/bulk download — the bulk file is free). Lifts the last
     location cap. **Location is now fully data-fed** — with routing + school + broadband its
     confidence reaches 1.0 (Wimberley → location 83.1, conf 1.00).

## Phase 2 — The ownership stack (turns a filter into a pipeline)
5. **County CAD** → acreage, ag exemption, absentee/out-of-state owner, entity vs.
   individual, deed-date tenure. **Travis LIVE** (`CountyCadConnector`, TCAD parcel
   layer): a point query returns real owner + acreage and drives the acquisition
   sub-score (a Bell Telephone parcel resolved to out-of-state entity owner, acquisition
   25→49). **Travis + Hays + Williamson LIVE** — the connector carries a per-county config
   (owner-state field vs. address parse, deed-date format, data vintage). Hays runs at
   lower confidence (2019 San Marcos vintage); Williamson is daily. *Queued:* more counties
   one at a time; endpoints are per-county.
   - **No statewide live shortcut.** The TxGIO statewide parcel service
     (`feature.geographic.texas.gov/.../stratmap_land_parcels_48_most_recent`) advertises
     Query but rejects every query op — it's map-tiles only. Guadalupe and most small
     corridor counties have no discoverable public parcel REST (appraisal data sits on
     vendor `esearch` sites).
   - **The scalable path for the rest:** the same StratMap parcel data is a *free per-county
     download*. `LocalCadConnector` now ingests that native common schema directly
     (`owner_name`, `mail_stat`, `legal_area`, `date_acq` → entity / out-of-state / acreage /
     tenure), so any county works by dropping its free export in `cad_local/<County>.json` —
     no license, no per-county code. Live REST stays a nice-to-have where it exists.
   - **Comal CAD — blocked on public access.** The County Engineer's ArcGIS server
     (`cceo.co.comal.tx.us/arcgissrv/.../Layers/Land`) exposes only *county-owned*
     property (boat ramps, facilities), subdivision plats, and land surveys — not
     owner-attributed appraisal parcels. The Comal Appraisal District's owner/acreage
     data appears to be vendor-hosted with no open REST endpoint. **Wired anyway via
     the bring-your-own-data path** (`LocalCadConnector`): license/export Comal AD data
     to `cad_local/Comal.json` keyed by APN and the county scores like any other — the
     data purchase is the only remaining human step. The plats layer (Land/2) is
     separately useful for the pre-1988 legacy-lot pipeline.
   - Next public-REST candidates to wire instead: Hays (San Marcos AppraisalData
     service) and Williamson, both of which publish parcel layers.
6. **County Clerk** → liens, probate, heirship, deceased owner. **Handled, deliberately
   not by scraping.** These distress records sit behind captcha/login portals with
   restrictive terms, and they are exactly the signals the conduct rules exist to protect
   — scraping distress portals is both terms-violating and the wrong channel. So they are
   sourced through the operator's legitimate records access (title company / records
   subscription / the clerk's office) via the BYO local path (dotted `ownership.*` keys),
   and the engine's job is the **quarantine**, which is now enforced end to end:
   `score_acquisition` routes any distress signal to `conduct=SENSITIVE`, and that flag now
   survives into every output — human (`BUY-LIST ELIGIBLE: NO`), JSON (`buy_list_eligible`,
   `sensitive_signals`), and a `landbacktest` guard. Distress parcels cannot leak into a
   ranked buy list.
7. **Tax delinquency** → `ownership.tax_delinquent_years`. Same channel and same quarantine
   (delinquency is a SENSITIVE signal). Public tax-suit / struck-off lists exist (law-firm
   sites) as a future parse target, terms permitting; until then, BYO through records access.

## Phase 3 — Prove the number means something
8. **Backtest** (`landbacktest.py`). Two halves: **self-consistency LIVE** — 8/8 checks
   that a better input never scores worse (public water ≥ well, dry ≥ flooded, near ≥ far,
   good ≥ bad) plus gate discipline and band honesty; run it as a regression test after any
   scoring change. **Calibration awaits** broker-verified verdicts: add a 0–100 expert read
   to a `Reference` and set `verified=True`, and it reports band coverage (is the band
   honest?) and mean error. Pairs with the two phone calls — *those calls are yours.*
9. **Terrain deduction** — **DONE**. `Parcel.avg_slope_pct` fed live by `UsgsSlopeConnector`
   (USGS 3DEP elevation, one getSamples call over the parcel box). `score_physical` now
   applies a graded slope penalty and shrinks usable acres. Verified against real DEM:
   Bandera 24.8% slope → physical 58 ("steep"), Guadalupe 1.4% → 73 ("gentle"). Box estimate
   until exact CAD geometry lands (same upgrade path as FEMA).

## Phase 4 — Widen and package
10. Close the county lot-size gaps so more than two counties score on real rules.
    **Still open — now the single highest-value item** (see the top of this file).
    Protocol: `docs/gap-closure-protocol.md`.
11. **Batch scan + ranked buy list** per county. **DONE.** `platform/etl/score_to_db.py`
    scores a whole county from stored attributes; `platform/etl/export_scored.py` ranks and emits
    the best-first, excluding gate-failures and quarantining SENSITIVE conduct.
    Verified across 14 counties.
12. **Product UI**: enter an address → scorecard. The map front-end now exists
    (`platform/app/`) — dataset switcher, sub-score coloring, score filter, ranked
    list, per-parcel popup — because the operator reopened this work by directing
    the engine/platform merge. Address→scorecard search is still open.

## Phase 5 — One system  ✅ done
13. **Merged the engine and platform branches.** Engine as the core, PostGIS + map
    bolted on as datastore and front-end. Duplicate implementations removed, the two
    genuinely-additive bulk tools kept, docs unified. See `docs/MERGE-PLAN.md`.
    Along the way: the confidence model was fixed so independent unknowns *compound*
    rather than being capped at the single worst gap, and the map was made to survive
    an unreachable basemap instead of rendering nothing.

---

### Standing discipline (never dropped for speed)
- Primary source beats summary; archive every fetched doc; re-verify on TTL.
- Unknown lowers confidence — it is never assumed to a value.
- SENSITIVE acquisition signals (probate, heirship, delinquency) route to conduct
  handling, never a silent buy list.
- Counsel sign-off before any capital moves. Nothing here is legal or financial advice.
