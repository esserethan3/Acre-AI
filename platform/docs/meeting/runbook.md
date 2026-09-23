# ACRE AI — workshop runbook (2026-09-24)

One workflow, shown three times on three real properties: **find a property → understand the findings →
compare alternatives → inspect the evidence → save or export the decision brief.** Everything below was
rehearsed in a browser at 1920×1080 on 2026-09-23 against the release build (branch
`claude/real-estate-scoring-platform-ncahlg`; the demonstrated commit is the branch tip, `git log -1`).

## 1. Open it

| | |
|---|---|
| URL | `http://127.0.0.1:8300` on the demo machine (the portal binds locally; put a laptop with the repository, the index and the water stores in the room) |
| Start | from the repository root: `python3 platform/portal/app.py`. `/health` answers in about 1.5 s and the index is warm at about 3 s, but wait for **`"parcel_ready":true`** (about 30 s on this machine): `curl -s http://127.0.0.1:8300/health` — that is the moment every site line's stores and the rule files are loaded |
| Warm-up (do this before the room fills) | after `parcel_ready`, run the demonstration search once and open each of the three properties once. Measured 2026-09-23 after ready: first Comal property 1.9–2.5 s, the other two 0.5–0.6 s, repeats 0.2–0.4 s. A page asked for during the warm-up shows "Reading … N s so far" and waits for it (evidence register § E) |
| Sign in | workspace **Acre Demo**. The two accounts (admin `demo@acreai.com`, analyst `analyst@acreai.com`) and the password are in `cad_local/.portal_bootstrap.json` on the demo machine — read it there, do not print it or paste it into slides |
| Browser | Chromium/Chrome, full screen at 1920×1080; the pages were laid out and checked at that size |
| Restart | `Ctrl-C` the process (or `pkill -f "platform/portal/app.py"`), start it again, wait for `/health`, open one parcel to warm it. Saved projects, sites and reports live in `cad_local/portal.sqlite` and survive a restart |
| Reports | the Reports page lists every memo generated with **who can open** its link: *Anyone with the link* (no sign-in; unguessable token) or *This workspace only* (members signed in; a stranger gets "no such report", signed out gets a sign-in page), and an optional lapse (7 or 30 days). Revoking removes the HTML, PDF and markdown. For the room: set memos shown on screen to *This workspace only* unless one is meant to leave |
| If the network drops | everything the demo shows is local except the basemap tiles behind the map (CARTO) and a live aerial not yet cached; the portal's type is served locally. Without the network the map shows parcels on a blank background and an uncached aerial says it is unavailable — the scores, memos and evidence are unaffected |

## 2. The three properties (all scored for **master-planned residential · 10 MW · 800 acre-ft/yr · 100–600 acres**)

| # | Parcel | Where | Result | Why it is in the demo |
|---|---|---|---|---|
| 1 | **Comal County 740306006801** | 100.7 ac, New Braunfels ETJ, off I-35 north of New Braunfels (29.77575, −98.05301); Crystal Clear SUD water CCN, no sewer CCN; Trinity aquifer; Comal Trinity GCD / Edwards Aquifer Authority | **76 · LIKELY GO** · 93% of inputs measured | the strong one: every measured component at 45 or better; 2% floodplain, no floodway; freeway exit 0.8 mi |
| 2 | **Comal County 740206013027** | 146.0 ac, Bulverde ETJ (29.73984, −98.46141); SJWTX water CCN; Comal Trinity GCD | **48 · LIKELY NO-GO** · 89% measured | the constrained one: 100% of the parcel in the FEMA 1% floodplain and 69% in the regulatory floodway (NFHL) — development scores 0 and the page says why |
| 3 | **Kendall County 1-0576-0003-0020** | 150.4 ac, unincorporated, west of Boerne (30.10335, −98.70217); no water or sewer CCN; Edwards-Trinity aquifer; Cow Creek GCD; Hill Country PGMA | **54 · INVESTIGATE** · 86% measured | Cow Creek GCD's verified cap (0.7 af/ac/yr: 105 af/yr on 150 ac against 800 asked) and the evidence gap: no certificated provider, 0 supply wells on record within the radius, no TWDB observation well within 2 mi, nearest mapped public road 2.0 mi — the page labels each unknown and names who can answer it |

Direct links (paste into the address bar after signing in; the link carries the target, so the score is the
same as the search's):

- `#/site/Comal/740306006801?use=residential&load_mw=10&water_afy=800&acres_min=100&acres_max=600`
- `#/site/Comal/740206013027?use=residential&load_mw=10&water_afy=800&acres_min=100&acres_max=600`
- `#/site/Kendall/1-0576-0003-0020?use=residential&load_mw=10&water_afy=800&acres_min=100&acres_max=600`

The demonstration search (type it into the box at the top): **"100 to 600 acres in Comal County for a
master-planned residential community, outside city limits, water CCN, minimal floodplain"**. The chips it
reads: use master-planned residential · 100–600 acres · outside city limits · water service area (CCN) ·
Comal County. Property 1 is rank 1 of the Tier 1 list (24 of 296 matched parcels on 2026-09-23).

## 3. The five-minute demo

| Step | Click | Say | Expect | If it does not |
|---|---|---|---|---|
| 1 | Sign in; the search box; type the demonstration search; **Search** | "One sentence. It reads the use, the acreage, the jurisdiction and the water requirement, and screens every Texas account it holds." | the funnel: 12,461,694 analysed → 296 meet the hard requirements → 249 qualified → 24 Tier 1; the first row is Comal 740306006801, 76, LIKELY GO; its WHY column leads with the floodplain share | a blank table means the query is still running (first run 2–3 s); "Nothing qualified" means a chip was read too strictly — loosen the acreage |
| 2 | the first row | "The brief. Scored for what you asked, not for a default. The tiles are ordered by what matters to a residential community." | hero 76 LIKELY GO; "Scored for: master-planned residential … (your search)"; tiles Development 67, Commercial 74, Water 73, Transportation 83, Power 88, Land 100 | the first parcel of a cold process takes ~24 s — the warm-up in §1 prevents this in the room |
| 3 | scroll to **Water readiness** | "Every line is a public record with its source and date, or an estimate labelled as ours, or a question labelled as still to confirm. A well nearby is not a well on the property; a level is not a supply; the district's total is not this parcel's allocation." | VERIFIED FACT / ACRE ESTIMATE / REQUIRES CONFIRMATION tiers; the district and CCN lines with their sources | — |
| 4 | **Compare Sites** on each of the three, then **Compare sites** (rail) | "Same target, same rows, three answers: pursue, pass, investigate." | three columns 76 / 48 / 54; rows ordered by the target's weights; "not measured" and "none mapped" kept apart | the tray is in the browser's local storage; if it is empty after a browser change, add the three again |
| 5 | **Comparison memo**, then **Generate Report** on property 1 | "The decision brief, printable, with the same numbers." | the comparison memo opens in a new tab (1 GO · 1 INVESTIGATE · 1 NO-GO); the acquisition memo opens with 76 LIKELY GO and the aerial | pop-ups blocked: allow them for 127.0.0.1, or open the Reports page and click the memo |

## 4. The twelve-minute demo (adds the evidence and the honesty)

Steps 1–3 as above, then:

| Step | Click | Say | Expect |
|---|---|---|---|
| 6 | property 2's link; scroll to **Development readiness** and **Potential problems** | "A constraint the map supports: all of it floods and two-thirds is floodway. The engine says pass and says why; it does not hide the parcel." | 48 LIKELY NO-GO; "100% of the parcel in the 1% floodplain (FEMA NFHL)"; "69% in a regulatory floodway"; the two penalties |
| 7 | property 3's link; **Water readiness**, then the **Investigate** card | "An evidence gap, kept as a gap: no certificated provider, no observation well within two miles, no wells on record nearby. That is not evidence about the water, and the page says so — and it names the district and the letter that would answer it." | 54 INVESTIGATE; Cow Creek GCD's verified 0.7 af/ac cap (105 af/yr on 150 ac against 800); "no TWDB observation well within 2 mi — … not evidence about the water"; the road line "legal access unverified"; the research plan's questions with the authority for each |
| 8 | the **Groundwater district** and DFC lines on property 3 (Water readiness → lines) | "The district's own numbers: what it permitted, what it reports was pumped, its rainfall record — district-wide facts, never this parcel's share." | Cow Creek GCD's FY 2024-25 production against its permitted total, with the report named |
| 9 | **Export GIS** (CSV) on the search page, and **Share** on property 1 | "What leaves the room carries the same numbers and the same target." | the CSV row reads 75.9 / LIKELY GO for 740306006801; the copied link opens the page scored for the same target |
| 10 | **Save Site** → "Create and add" a project → reload → **Sites** | "A shortlist that survives a reload, with the reason each parcel is there." | the parcel appears in the Sites list under the project at stage *identified* |

## 5. Let the group choose (the segment where they pick the property)

- **By address or coordinates:** type an address with its city and state, or `lat, lon`, into the search
  box → "Find a parcel" lists the nearest accounts with their distance from the point; the first row is the
  closest centroid, not always the tract under the point (the page says so). Try `29.77575, -98.05301`
  (property 1 is 0 ft away).
- **By description:** "300 to 800 acres in Hays County for a master-planned residential community, outside
  city limits" — any county, any acreage band, any of the four uses.
- What to say when their parcel scores low or thin: read the "Potential problems" card and the "% of inputs
  measured" figure aloud. A low score with a stated reason is the product working; "not measured" is not a
  finding.
- Counties: 253 of 254 are in the index; Donley is not (its parcel geometry is not public).

## 6. All-day workshop agenda (proposed)

| Time | Block | Outcome |
|---|---|---|
| 09:00 | The workflow on the three properties (§3, then §4) | the group has seen a pursue, a pass and an investigate with their evidence |
| 09:45 | Their properties (§5) — three to five parcels they bring | each parcel's brief generated and saved to a project |
| 10:30 | Break | |
| 10:45 | Water, in depth: registers, levels, production, DFC tracking, what is and is not on a parcel line; the coverage matrix and the request queue (64 letters prepared, none sent) | the group knows exactly what the water estate holds and what it does not |
| 12:00 | Lunch | |
| 13:00 | Evidence and exports: memo, comparison memo, CSV/GeoJSON/KML, share links, the markdown twin; the security posture (`platform/docs/portal-security.md`) | the group can reproduce every number in the evidence register |
| 14:00 | The fair evaluation (`evaluation-plan.md`): same properties, same criteria, written answers; pilot scope, decision owner, acceptance criteria, review date | a signed-off plan or the edits that would make one |
| 15:00 | Hard questions (`hard-questions.md`) and open floor | |
| 15:45 | Close: what the pilot starts with, who owns it, when we review | |

## 7. Recovery and fallback

| Symptom | Do |
|---|---|
| The page does not load | `curl -s http://127.0.0.1:8300/health`; if nothing answers, start the portal (§1) and wait for `"ready":true`; if it still fails, read the last lines of the console the process prints |
| A parcel page spins for twenty seconds | it is the first parcel of a fresh process; wait, then warm the other two |
| "Nothing qualified" | loosen the acreage band or drop a chip; the chips show what was read |
| No aerial / no outline on a site page | the machine cannot reach the Planetary Computer or TxGIO; everything else on the page is local and unaffected |
| Fonts look different | the page's web font did not load; the fallback font is intended and nothing else changes |
| The portal cannot be started at all | open the newest folder under `platform/docs/meeting/fallback/` — each is named for the commit it was generated from and its README names the commit, the index's build date and the date generated (`baseline_38ba7a0/` is the first release's pack, with the rehearsal screenshots). The memos and the comparison memo as PDFs (with markdown twins), the Tier 1 CSV and the GeoJSON open offline |
| A number on screen disagrees with a memo | generate the memo again from the page (the memo is written from the page's own target); if it still disagrees, that is a defect — note the parcel and the target and do not present the number |

## 8. Timed rehearsal (a person runs this on the meeting machine; status: **pending**)

| Step | Pass when | Time budget | Time taken | Notes |
|---|---|---|---|---|
| Start the portal, wait for `"parcel_ready":true` | `curl -s http://127.0.0.1:8300/health` shows it | ≤ 60 s | | |
| Sign in (credentials read from the bootstrap file on the machine, never shown) | home page | ≤ 5 s | | |
| Run the demonstration search | Comal 740306006801 first, 76 LIKELY GO | ≤ 5 s | | |
| Open each of the three properties | hero and "What decides this" visible; Kendall lists its two named blockers | ≤ 3 s each | | |
| Open the evidence register on Kendall | "Records disagree": legal 124.6 ac vs roll 150.4 ac | ≤ 5 s | | |
| On property 1, find the **cropland (CDL)** row in Commercial | "USDA NASS Cropland Data Layer 2025, 30 m" with the class mix and the caveat; a non-Comal/Kendall parcel says "not evaluated" in the evidence view | ≤ 5 s | | |
| Compare the three | the "What decides this" and "Evidence" rows filled | ≤ 10 s | | |
| Generate the memo for property 1; set it to *This workspace only*; open the link in a private window | the private window asks to sign in (401 page) | ≤ 15 s | | |
| Kill the portal and restart it (recovery drill) | back to `parcel_ready` | ≤ 60 s | | |
| Unplug the network; reload a property | scores and memo unchanged; basemap blank; fonts intact | — | | |
| Open the fallback pack's newest folder | four PDFs open offline | — | | |
| Read `answer-sheet.md` aloud once, timing each of the six answers | each answer under 30 s, the numbers match the page | — | | |

Who ran it, when, on which machine, the commit: ______________________

## 9. Known limitations to state, not hide

- The launch gate reports NOT LAUNCH READY on the development machine for one critical reason: 0.5 GB of
  disk headroom on a fixed allowance. It does not affect the demo; the demo machine should have ≥ 5 GB free.
  Four advisories (10 counties converted before the converter kept books; one tax-roll file predating its
  ledger; 3,226 parcels sitting outside their filed county's boundary; 1,532 accounts with acreage 0.0) are
  provenance notes, not blockers.
- Donley County is absent from the index.
- The success-probability figure reads "not yet calibrated" everywhere: it needs 200 recorded diligence
  outcomes and has none. Say so if asked.
- "Research 0 of N verified" counts the open questions the investigation plan lists; none has been put to an
  authority yet.
- Share links are unauthenticated by design (unguessable, revocable); the site-page link copied by **Share**
  needs a sign-in.
- Districts, service areas, aquifers and Edwards zones are read at the parcel's centroid: point membership
  only. That does not mean the whole parcel is inside, and a parcel across a line is not flagged. The layers
  are the agencies' own geometry, unsimplified since 2026-09-23 (`answer-sheet.md` §3). The Kendall
  "no district" case (D1) is closed. 35 of the 5,729 earlier district contradictions remain boundary-sensitive
  and unresolved. The district's own map decides.
- The cropland line (USDA CDL 2025) is held for Comal and Kendall only. It is a one-season satellite
  classification, not what is planted now.
