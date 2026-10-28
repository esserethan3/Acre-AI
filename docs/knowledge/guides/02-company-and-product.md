# The company and the product

Acre AI is a Texas land-acquisition intelligence product being built by Ethan Esser; its county records requests go out
under Seven Arrows Investments (the name on the request forms and the clerk email rules). Sources:
`platform/docs/company-plan.md` (2026-09-06), `platform/docs/pilot-packet.md`, `README.md`, `ROADMAP.md`,
`platform/docs/data-sourcing-and-product.md`.

## The one sentence

**Tell Acre AI what you want to build, and it identifies the Texas sites most likely to actually work — before you
spend months and hundreds of thousands of dollars on diligence.**

Not a parcel map and not a lead list: a **site readiness engine**. Every parcel in Texas (about 12.1 million) is screened
against a stated target — the use, the electric load, the water, the acreage, the distances that matter — and comes back
with a verdict, the reasons, and what is fact, what is Acre's estimate and what still needs an engineer's or a utility's
answer.

## Who pays

| Segment | What they ask | Why they pay |
|---|---|---|
| Data-center developers and hyperscalers | "150 MW, 345 kV within 3 miles, 1,500 acre-ft/yr, 200–600 acres, Central Texas" | Power and water are the whole decision; a site that fails either costs a quarter of diligence |
| Industrial and manufacturing developers | "50–300 acres, rail within 2 miles, an exit within 10, 138 kV" | Freight and utilities decide the pro forma; speed to a short list wins the tenant |
| Master-planned residential and land developers | "500–2,000 acres between San Antonio and Austin, water CCN, outside city limits" | Water, entitlement and the county's rules decide lot yield |
| Land investors | "100–1,000 acres within 40 miles of Houston, under $8,000/acre, held 15+ years" | Growth, roll signals and buyer fit find tracts before the market does |

The films made in October 2026 are aimed at **land developers** (subdivisions and master-planned communities), shown in
the portal's developer presentation mode — facts and sources, no scores.

## Products and pricing (plan)

| Product | What it is | Price |
|---|---|---|
| **ACRE Intelligence** | the portal: AI Search, Site Intelligence pages, projects and the pipeline, memos, monitoring and alerts | $50–100k / yr |
| **ACRE Data / API** | the same funnel, site payloads and readiness scoring under a bearer key | $100–250k+ / yr |
| **ACRE Enterprise** | Intelligence + API, custom criteria and weights, onboarding, outcome reporting, multi-team workspaces | $150–500k+ / yr |

Tiers: Pilot (one workspace, one project, 90 days, $15–25k credited against the first year, in exchange for recorded
outcomes), Professional ($30–50k), Enterprise ($75–150k), Enterprise + API ($150–300k), custom engagements (a county
encoded to order, a criteria model trained on the customer's outcomes, a data room for one transaction).

**The $10M math**: 20 customers × $100k = $2.0M ARR; enterprise data businesses with a proprietary asset trade at 5–8×
ARR. Cost base small: public-domain data with no recurring vendor licence fee, one statewide index, memos in under a
second.

## The moat (in the plan's words)

Not the data (it is public) and not the code (replicable in a year), but: (1) **254 counties of encoded, cited rules**
with their verification status — the same 40-acre tract yields 4 lots or 40 depending on a county rule no vendor sells;
(2) the criteria language customers teach Acre; and (3) **the outcomes** — every site Acre recommended, what happened to
it and why it died — which nobody else has and which compounds with every customer.

## The design-partner pilot (`pilot-packet.md`)

Five partners (two data-center, one industrial, one master-planned residential, one land investor). The twenty-minute
demo runs live on the prospect's own criteria: the funnel over every Texas parcel; the #1 site's verdict and reasons;
power, water and development reads; the prospect's own site side by side; the memo in under a second; the pipeline,
outcomes and alerts. The quarterly **money-saved number**: diligence not spent on sites marked NO-GO or rejected at
"viewed" + weeks saved to a short list × the weekly cost of a search + sites found that the partner's brokers had not
surfaced × a finder's-fee equivalent. **Never talk past a missing row — the honesty is the pitch.**

## What the company does not claim

- No site is promised power or water; the engine says who must answer and what to ask.
- Without a licensed feed, price figures are assessed comparisons, and the memo says so.
- The success probability stays "not yet calibrated" until 200 outcomes exist.
- Owner names, mailing addresses, situs and legal descriptions never leave the licensed county files; the portal
  serves ownership flags only.
- Nothing is legal or financial advice; statutory items need a Texas land-use attorney before capital moves.

## Targets for 2028

| Metric | 2026 (now) | 2027 | 2028 |
|---|---|---|---|
| Paying customers | 0 (demo workspace) | 5 design partners → 10 | 20 |
| ARR | — | $0.5–1.0M | $2.0M+ |
| Recorded outcomes | 0 | 200 (the model fits) | 1,000+ |
| Counties with rules read from an instrument | 145 of 254 | 200 | 254 |
| Memos generated | — | 2,000 | 10,000 |
