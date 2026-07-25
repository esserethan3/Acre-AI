# Continuation Plan

**State as of 2026-07-21:** 13 counties, mean verification 61.8%, 22 blocking gaps, 2 counties ready to score (Travis 82%, Comal 91%).

**Why this file exists:** a single conversation has finite context. This session spent most of its budget on retrieval and parsing. Rather than start work that can't be finished, this hands off cleanly. Open a fresh session, attach `county_rules.yaml` and `county_rules.schema.json`, and start at whichever track below you want.

---

## The one-paragraph brief

We are building a Texas land acquisition and subdivision-feasibility engine for a 13-county Austin / Hill Country / South Central corridor. The architecture is gate-then-score: hard binary gates (water permitting, lot-size floors, legal access, floodplain) run *before* any 0–100 score is emitted, so the engine refuses to score rather than guessing. Every fact carries provenance with a status, severity, source URL, and TTL. A county with unresolved BLOCKING gaps cannot be scored at all — that's enforced by the `SPEC_INCOMPLETE` universal gate. This is deliberate: a fabricated lot minimum propagates straight into yield, into pro forma, into a bid.

---

## Track A — Close remaining lot-size gaps (8 counties)

All documents are LOCATED. This is parsing, not hunting. Highest value first:

| County | Where the number lives | Now |
|---|---|---|
| **Hays** | Ch. 715 (pp. 71–83) + Appendix A OSSF Rules of the Jan 17 2025 PDF | 74% |
| **Comal** | Comal County On-Site Sewage Facility Order (separate doc, cceo.org) — last gap | 91% |
| **Kendall** | Development Rules Table 5-1 — **portal blocks robots, manual download required** | 70% |
| **Medina** | Subdivision Rules 2/10/2025 | 66% |
| **Guadalupe** | Adopted 1/9/2024 + parse the 2/13/2025 **redline** | 64% |
| **Burnet** | Separate Burnet County OSSF Regulations | 63% |
| **Blanco** | Resolve 2016 vs 2019 version first, then parse | 61% |
| **Bandera** | Subdivision regs rev 1/11/2024 + OSSF Order | 58% |
| **Atascosa** | 2011 regs — **confirm these are still current before parsing** | 60% |

**Method:** fetch the PDF, extract the lot-size table by water source × sewer source, capture *every* cell, write to `counties[name].lot_size_rules[]` with full provenance. Never infer one county's rule from another's.

---

## Track B — Two phone calls

Nothing surfaced online for these after repeated searching. Absence from the web is not absence of rules.

- **Gillespie (34%)** — no regulations document located. Confirmed to run an active OSSF program, so an order exists. Call Environmental Health / Development Services.
- **Real (28%)** — no document located. Consistent with operating on bare statutory Ch. 232 minimums, but unconfirmed. Call the County Clerk.

Use the script in `gap_closure_protocol.md` — the one that asks for a section number. Staff who are guessing hesitate at that question.

---

## Track C — High-value research items

1. **TCEQ PGMA boundary layer.** Kendall is confirmed to contain a Priority Groundwater Management Area. This is likely the most underweighted constraint in the corridor and probably covers parts of several counties. Pull the authoritative spatial layer, not a county attribute.
2. **Comal amendment outcome.** Public hearing was set for June 11, 2026 — that date has passed. Call the County Engineer. Ask whether minimum lot size changed and whether Ch. 245 vesting protects pending applications.
3. **Confirm the pre-1988 legacy-lot date** against 30 TAC 285.4's effective-date provision. The whole legacy-lot thesis rests on it.
4. **SB 1708 and the condominium carveout** — get enrolled text and effective dates. Both open entitlement paths that bypass platting. Counsel review required before relying on either.
5. **EAA withdrawal-rights transfer pricing.** Inside EAA counties, water is a purchasable asset with a market price. Needs its own feed.

---

## Track D — Build the engine

Two counties are live, which is enough to build against. Suggested order:

1. **Loader + validator.** Parse YAML against the schema, enforce jurisdiction-precedence monotonicity, mark STALE anything past its TTL, compute `ready_to_score`.
2. **Gate evaluator.** Universal gates, then county gates. Emit reason codes and route *curable* failures to a value-creation queue rather than the discard pile — a parcel that fails only on ETJ status is an opportunity, not a reject.
3. **Yield solver.** `min_lot_acres = MAX(state_floor_285_4, county, gcd, city_etj)`. Apply the per-county area-measurement rule (Hays excludes private road easements, Medina counts flagpole area, Kendall uses gross) — this is not a global setting.
4. **Scoring.** Six sub-scores, weighted by strategy profile. Same parcel scores differently under `hold_and_entitle` vs `develop_and_sell_lots` vs `recreational_hold`.
5. **Scrapers.** 16 targets defined. Start with `htgcd_drought_v1` and `eaa_cpm_v1` — those two gate real decisions today.

---

## Things that must not get lost

**Five acres is the corridor's structural planning unit.** It traces to the Model Subdivision Rules (31 TAC ch. 364), which prohibit residential development with 2+ lots of five acres or less absent adequate water and sewer. Every threshold catalogued here sits on one side of that line or the other. Test every strategy against it.

**No GCD is not water availability.** Williamson has no groundwater district, and a naive model will therefore score it highest on water. That is backwards. It is an absence of management and measurement on the same stressed Trinity that is failing in Hays — and the county's own government says it is oversubscribed west of I-35.

**Pre-1988 legacy lots carry density that cannot be recreated at any price.** Every county here now imposes 1 to 5.01 acre minimums. An old small platted lot in a recorded pre-1988 subdivision is a grandfathered entitlement. Build the pipeline off county clerk map records.

**Chain of division, not just chain of title.** Burnet withholds septic permits for unrecorded subdivisions; Guadalupe withholds driveway permits for tracts created in violation. Buying a tract that was illegally created inherits the defect.

**Regulatory tightening risk is real and datable.** Two 89R bills aimed at restricting groundwater-reliant development in this corridor (HB 4637, HB 2015) failed on timing, not merits — one drafted with a sitting Kendall commissioner. The 90th convenes January 2027.

**One fragment stays unencoded.** Kendall's *"is less than 10 acres, or any lot is smaller than 3 acres."* Context is truncated; it could be an exemption trigger, an aquifer-testing trigger, or a lot-size rule. Read the full sentence from the primary document before it goes in.

---

## Standing discipline

- Primary ordinance beats news summary, always. This session already corrected one error that came from a news article (Comal's regs are adopted 9/3/2020, not "1985 still in effect").
- A phone answer is enough to unblock modeling, never enough to underwrite a bid.
- Archive every PDF to `/sources/<county>/`. County sites reorganize and links rot.
- Re-verify on TTL. Drought stages 30 days, ordinances 180, statutes 365.
- Counsel sign-off before capital moves. Nothing in this spec is legal advice, and the aggressive plays (condominium carveout, five-lot phasing, 10-acre exemptions) are exactly the ones that go badly without a lawyer.
