# Gap Closure Protocol — 29 Blocking Fields, 13 Counties

> **STATUS 2026-08-26 — Tracks A and C substantially complete.** A document pass
> closed every Track A gap that a document *can* close: 11 of 14 counties
> (Llano now included) derive `ready_to_score: true` from provenance. Specials
> C.1 (Williamson: no GCD, no PGMA), C.2 (Comal Order 565 adopted 6/11/2026),
> C.3 (5.01 ac confirmed in the adopted text), C.5 (Real adopted regs 12/9/2024)
> and C.7 (LCRA thresholds) are closed. Still open: **Blanco** (Track B — the
> only adopted text is offline, drafts are not law; one phone call), C.4
> (Travis conjunctive/disjunctive — written interpretation), C.6 + the boundary
> polygons (spatial layers, phase 6). Field note #1 proved out twice more:
> Blanco AND Llano both migrated domains since the URLs were recorded.
>
> **2026-12-29:** Blanco is closed (its adopted rules, now of October 13, 2026, are read), and so is C.4: the Travis
> County Code itself sets the two limits side by side with an "or" (482.216(b)(2)).

**Target:** every county reaches `completeness.ready_to_score: true`
**Method:** batched by acquisition channel, not by county. Working county-by-county is the slow way — you re-learn the same procedure 13 times. Working gap-type-by-gap-type, you learn it once and run it 13 times.

---

## Field notes from the first two closures (2026-08-07)

Four things that cost time on Burnet and Blanco and will repeat on the other ten:

1. **The stored URL is probably dead.** Burnet migrated to CivicPlus; every
   recorded Burnet URL 404s. Navigate the county site fresh rather than trusting
   the stored `regulations_url` — and update it when you do.
2. **Lot sizing may not be where the last note said it was.** Burnet's note sent
   us to a separate OSSF order; the minimums were in the subdivision regulations
   themselves (Art. 3 §C.2). Search the main document before chasing a second one.
3. **Watch for a density cap that beats the lot minimum.** Blanco states a
   5-acre minimum *and* caps total lots at acres ÷ 6. The divisor governs yield —
   recording the stated minimum would overstate lots by 20%. `yield_bound`
   consumes the divisor, so record that.
4. **A draft is not law.** Blanco's current document self-labels DRAFT while its
   cover lists an approval date. Values were parsed and recorded as
   `candidate_value` with status UNVERIFIED, so the county correctly keeps
   scoring on statutory floors until a human confirms. Never promote a draft.

**The fastest close is a phone call.** Ask one question: *"Which document and
revision date are the county's currently adopted subdivision regulations, and
what is the minimum lot size for a lot on an individual well with septic?"*

## The structural insight

Of 29 gaps, **22 are the same two questions asked of 11 different counties:**

1. What are the county's adopted subdivision regulations, and what's the current amended version?
2. What is the minimum lot size when served by OSSF (septic), broken out by water source?

The remaining **7 are one-off specials.** So this is not 29 research tasks. It is:
- 1 repeatable procedure × 11 counties (Track A + B)
- 7 bespoke items (Track C)

Do not start with the specials. Run the bulk procedure first — it builds the muscle memory and often answers the specials incidentally.

---

## Verification standard

A field may only be marked `VERIFIED` if **all** of these hold:

- Sourced from a **primary ordinance PDF, county code, or agency page** — not a news article, not a title company blog, not a land brokerage's "guide to X County"
- The document shows an **adoption or amendment date**
- The **specific section number** is captured, not just the document
- If the answer came by phone, the staffer's **name, title, date, and the section they cited** are recorded — and a document request is filed to back it up

A phone answer alone is `MATERIAL`-confidence at best. It is enough to unblock modeling. It is **not** enough to underwrite a bid. Two different bars, and the spec tracks them separately.

> **Anti-pattern:** a county employee saying "it's usually about an acre" is not a rule. Get the section. Counties have been sued over exactly this ambiguity.

---

# TRACK A — Document retrieval (do this first, ~60% of gaps)

Most Texas counties publish subdivision regulations as a PDF. This track is pure retrieval and parsing. No phone calls.

### A.1 — Locate the current adopted regulations

For each county, search in this order and **stop at the first primary hit:**

```
site:<county>.gov subdivision regulations filetype:pdf
site:<county>.gov "subdivision rules"
<County> County Texas subdivision regulations adopted commissioners court
<County> County development regulations OSSF minimum lot
```

Known-good starting points already confirmed:

| County | Entry point | Status |
|---|---|---|
| Comal | comalcounty.gov DocumentCenter/View/2206 | ✅ located, needs full parse |
| Kendall | kendallcountytx.gov DocumentCenter/View/449 (amd. 8/31/23) | ✅ located, needs full parse |
| Travis | traviscountytx.gov/tnr | ✅ web rules confirmed |
| Hays | hayscountytx.gov/development-services | ⬜ locate |
| Blanco / Burnet / Gillespie / Bandera / Medina / Atascosa / Williamson / Guadalupe / Real | — | ⬜ locate |

### A.2 — Parse for these exact things

Once the PDF is in hand, extract in this order. These are the fields the engine needs; everything else in the document is noise for now.

1. **Adoption date + full amendment history.** If you can't find an amendment log, the version you have may be superseded. Ask for the log.
2. **Minimum lot size table.** Almost always cross-tabbed by water source × sewer source. Capture *every* cell, not just the one you care about — the engine takes the MAX across applicable rules and you won't know which applies until you have a parcel.
3. **How lot area is measured** — gross, net of easements, or net of ROW. Kendall measures on gross with specific easement treatment. This single definition can swing yield 10–15% on an irregular tract.
4. **Road standards** — ROW width, pavement width, base/surface spec, cul-de-sac radius, max grade. This is the largest single line item in your horizontal cost stack.
5. **Drainage / detention requirements.**
6. **Fiscal surety** — bond, LOC, or cash deposit; the time to build, and whether it runs from the approval or from
   the start of the work; how long the security must last; the bond for the upkeep afterwards, its share of the cost and
   its months. Comal requires improvements built within one year of approval. That's a carry-cost constraint, not a
   formality. State law caps the building bond at the estimated cost (§232.004, `state_rules.subdivision_bond`).
7. **What the county exempts from platting beyond State law**, and how it classifies divisions under §232.0015(a). The
   exemptions of §232.0015 itself hold in every county (`state_rules.county_platting_exemptions`), as vesting does
   (ch. 245): a county that prints them has given nothing of its own, so do not enter them in its record.
8. **Fee schedule.**

### A.3 — Write-back

Each extraction fills a specific YAML path. Do not free-text notes into the spec; it defeats the schema.

```yaml
counties[name=X].platting.regulations_url
counties[name=X].platting.last_amended
counties[name=X].lot_size_rules[]           # one entry per table cell
counties[name=X].platting.additional_requirements[]
```

Every write carries a `provenance` block. Every one. A field without provenance is treated as absent by the loader.

---

# TRACK B — Phone confirmation (~25% of gaps)

Some counties have no published regs, publish an obsolete version, or publish something ambiguous. Then you call.

**Who to call, in priority order:**
1. County Engineer's Office (Comal, Travis, Hays — these have real engineering departments)
2. Development Services / Permits
3. Environmental Health (owns OSSF specifically)
4. County Clerk (for the adopted order itself, if staff can't produce it)

### The script

> "Hi — I'm researching development feasibility on unplatted acreage in [County]. I have three quick questions and then a records request.
>
> **One:** what's the current adopted version of the county subdivision regulations, and when was it last amended?
>
> **Two:** for a residential lot on an on-site sewage facility, what's the minimum lot size — and does that number change depending on whether the lot is served by public water versus an individual well?
>
> **Three:** which section of the regulations is that in?
>
> And could you point me to where I can download the current adopted version, or tell me how to request a copy?"

**Why this script works:** it asks for a section number. Staff who are guessing will hesitate at question three. Staff who know will cite it immediately. That hesitation is your data-quality signal.

**Do not** ask "can I build X on Y acres" — you'll get a judgment call instead of a rule, and judgment calls don't generalize into a ruleset.

**Log every call** into `research_log.csv`:
```
county, date, office, staff_name, staff_title, question_id, answer, section_cited, followup_needed
```

---

# TRACK C — The 7 specials

Ordered by value-per-hour. Do them in this order.

### C.1 — Williamson County GCD jurisdiction ⚡ PRIORITY 1
**Why first:** binary answer, ~20 minutes, and it materially changes the strategic picture. Williamson is the highest-demand county in the set. If it sits outside Chapter 36 regulation while Hays is under moratorium, that asymmetry is a thesis in itself.

**Method:** TWDB maintains the authoritative GCD boundary layer. Pull the GIS layer directly rather than trusting any list — lists go stale, and districts consolidate.
- TWDB GCD index: `twdb.texas.gov/groundwater/conservation_districts/`
- TCEQ dated master contact list: `tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf`
- Cross-check Clearwater UWCD (Bell County) for any Williamson overlap

**Trap:** "not in a GCD" ≠ "unregulated." Confirm there's no special-act district, no subsidence district, and no pending district-creation legislation. Also confirm what happens at plat stage — the groundwater availability certification requirement under §232.0032 applies regardless of whether a GCD exists.

### C.2 — Comal regulation rewrite outcome ⚡ PRIORITY 2
Hearing was set for **June 11, 2026**; that date has passed. Call the County Engineer's Office and ask what was adopted and the effective date. Comal is your strongest develop-and-sell candidate — this gates the whole county.

Ask specifically: *did the minimum lot size provisions change, and is there a grandfathering or vested-rights provision for applications already filed?* Vesting under LGC ch. 245 may matter enormously here.

### C.3 — Comal OSSF minimum without public water ⚡ PRIORITY 3
The 1999 order set 1 acre **with public water**. The companion figure for an individual well was truncated in the source and is almost certainly larger. This is the single highest-value missing number in the spec. May be resolved by C.2.

### C.4 — Travis: conjunctive or disjunctive
The rule reads as 3-acre minimum on centralized groundwater, **or** lot count not exceeding acreage ÷ 4. The engine currently applies the conservative reading (both). Get a written interpretation from Travis County TNR. Swings western Travis yield up to 25% on the same tract.

Ask in writing, by email, so you have it in the file.

### C.5 — Real County: are there adopted subdivision regulations at all?
Small counties sometimes operate on bare statutory Ch. 232 minimums. Either answer is useful. If thin: cheap entitlement, but ask *why* nobody's developing there before treating it as opportunity. Usually the market answer is the real answer.

### C.6 — Atascosa: EAA boundary geometry within the county
Only *part* of Atascosa is inside EAA jurisdiction. County-level assignment is useless here — you need the polygon. Pull from EAA's Maps & GIS page (`edwardsaquifer.org/aquifer-science/maps-gis/`) and load as a spatial layer. Same treatment needed for the partial-coverage portions of Comal, Guadalupe, and Hays.

### C.7 — Burnet: LCRA Highland Lakes Watershed Ordinance
Confirm current boundary and standards. Adds a second permitting authority on top of the county for lakefront tracts — real premium, real permitting drag.

---

# Sequencing

| Phase | Work | Output |
|---|---|---|
| 1 | Track A retrieval, all 13 counties | PDFs in hand, sources catalogued |
| 2 | Track A parsing, lot-size tables first | ~15 gaps closed |
| 3 | C.1 + C.2 | Williamson + Comal unblocked |
| 4 | Track B calls for counties Track A didn't resolve | ~8 gaps closed |
| 5 | C.3–C.7 | remaining specials |
| 6 | Spatial layers (EAA, LCRA, recharge zones) | partial-coverage counties resolved |
| 7 | Counsel review pass | statutory items validated |

Phases 1–2 are pure desk work and should be done before any calls. Half the phone calls disappear once you've actually read the documents.

---

# Standing rules

**Re-verify, don't cache.** Every `provenance` block carries `ttl_days`. Drought stages get 30. Ordinances get 180. Statutes get 365. When a field goes `STALE`, the loader flags it and the county drops out of `ready_to_score` until refreshed. This is deliberate — a stale ruleset that still scores is more dangerous than no ruleset.

**Never infer one county's rule from another's.** Travis's 5-acre floor tells you nothing about Hays. The temptation to fill a gap by analogy is the single most likely way bad data enters this system.

**Counsel sign-off before capital.** Anything at the statutory level that opens a way around platting needs a land-use
attorney's read before you rely on it. The two that stood here until December 29, 2026, SB 1708 and a condominium
carve-out from platting, were bills of 2025 that never became law (`state_rules.failed_legislation_89R`,
`state_rules.condominium_carveout`).

---

# Output artifacts

1. `county_rules.yaml` — updated in place, every field with provenance
2. `research_log.csv` — every call and document retrieval, timestamped
3. `/sources/<county>/` — archived PDFs of every primary document, or since December 29, 2026 the passages used
   (`NAME.excerpt.txt`, with the file's address, day and sha256), because county websites reorganize and links rot
4. an open-questions note — anything a staffer couldn't answer, routed to counsel

The archive in (3) matters more than it looks. When a county reorganizes its site in eighteen months, your `source_url` fields all break, and the archived PDF is the only thing standing between you and re-doing this entire exercise.
