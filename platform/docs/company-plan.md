# The company plan: the Texas Site Readiness Engine

_2026-09-06. The goal is not software worth $10M; it is a company a buyer can
justify paying $10M+ for. The difference is customers, outcomes and a data
asset nobody else holds._

## The one sentence

**Tell Acre AI what you want to build, and it identifies the Texas sites most
likely to actually work — before you spend months and hundreds of thousands
of dollars on diligence.**

Not a parcel map. Not a lead list. A site readiness engine: every parcel in
Texas (12,122,481 of them, 253 counties, 248 engine fields each) screened
against a stated target — the use, the load, the water, the acreage, the
distances that matter — with a verdict, the reasons, and what is fact, what
is Acre's estimate and what still needs an engineer's or a utility's answer.

## Who pays, and how much

Twenty enterprise customers at roughly $100k a year is a $2M business a
buyer values at $10M+ once the outcome dataset exists. The buyers:

| Segment | What they ask | Why they pay |
|---|---|---|
| Data-center developers and hyperscalers | "150 MW, 345 kV within 3 miles, 1,500 acre-ft/yr, 200–600 acres, Central Texas" | Power and water are the whole decision; a site that fails on either costs a quarter of diligence |
| Industrial and manufacturing developers | "50–300 acres, rail within 2 miles, an exit within 10, 138 kV" | Freight and utilities decide the pro forma; speed to a short list wins the tenant |
| Master-planned residential | "500–2,000 acres between San Antonio and Austin, water CCN, outside city limits" | Water, entitlement and the county's gates decide lot yield; the gates are encoded for every county, 151 of them from a document of the county's or its groundwater district's |
| Land investors | "100–1,000 acres within 40 miles of Houston, under $8,000/acre, held 15+ years" | Growth, roll signals and the buyer fits find the tracts before the market does |

## The products

| Product | What it is | Price |
|---|---|---|
| **ACRE Intelligence** | The portal: AI Search, Site Intelligence pages, projects and the pipeline, memos, monitoring and alerts | $50–100k / yr |
| **ACRE Data / API** | The same funnel, site payloads and readiness scoring under a bearer key, for a customer's own GIS or model | $100–250k+ / yr |
| **ACRE Enterprise** | Intelligence + API, custom criteria and weights, dedicated onboarding, outcome reporting, multi-team workspaces | $150–500k+ / yr |

Pricing tiers inside those products:

| Tier | Scope | Price |
|---|---|---|
| Pilot | one workspace, one project, 90 days, a design-partner discount for recorded outcomes | $15–25k |
| Professional | one workspace, unlimited projects and searches, memos, monitoring | $30–50k / yr |
| Enterprise | several workspaces, roles, external consultants, priority data requests | $75–150k / yr |
| Enterprise + API | Enterprise plus the bearer-key API and exports at volume | $150–300k / yr |
| Custom engagements | a county encoded to order, a criteria model trained on the customer's outcomes, a data room for a specific transaction | quoted |

## The $10M math

- 20 customers × $100k = **$2.0M ARR**. Enterprise data businesses with a proprietary asset trade at 5–8× ARR; the outcome dataset (below) is what moves Acre from the low end of that range to the high end.
- The cost base is small: public-domain data with no recurring vendor licence fee ([data-rights.md](data-rights.md)), one statewide index that answers a screen in about a second, memos generated in under a second. Gross margin is software-like.
- The moat is not the data (it is public) and not the code (it is replicable in a year). It is (1) 254 counties of encoded, cited rules with their verification status, 151 of them read from a local document, (2) the criteria language customers have already taught Acre, and (3) **the outcomes**: every site Acre recommended, what happened to it, and why it died. Nobody else has (3) and it compounds with every customer.

## What is built (as of this plan)

- **Site Readiness Score**: Land / Power / Water / Wastewater (inside Water and Development) / Transportation / Development / Commercial, weighted by use, with LIKELY GO / INVESTIGATE / LIKELY NO-GO and the reasons (`readiness.py`).
- **Acre Water Intelligence**: "can this property realistically support N acre-ft/yr" as verified facts (aquifer, district, wells, CCN, water rights, surface water), Acre's estimate (yield against the target) and what requires engineering confirmation (test well, district permit, State Water Plan).
- **Acre Power Readiness**: the load's voltage class, the nearest qualifying line and substation, the utility, the county's queue and signed agreements, generation nearby, and what the transmission service provider must still answer. Acre promises neither power nor water; it narrows the search.
- **The funnel**: 12.1M parcels → the hard requirements → qualified → Tier 1, from a plain-language sentence (`criteria.py`), in about a second over the statewide index.
- **The portal** (`platform/portal`): login, workspaces with Admin / Analyst / Viewer / External-consultant roles, Home ("What are you trying to find?"), AI Search, Map, the Site Intelligence page, Projects with the pipeline board, Saved Searches, Sites, Tasks, the Digest, Reports, Alerts, Data / Exports, Team, Settings (with the webhook endpoints), and the bearer-key API.
- **The acquisition memo in 60 seconds**: seventeen sections, the tiers kept visible, PDF / markdown / share link, and CSV / GeoJSON / KML / Excel exports of any list.
- **Outcome recording**: identified → viewed → contacted → owner interested → LOI → diligence → rejected | closed, with the reason on the way out (`outcomes.py`), and the success-probability model that fits once 200 outcomes exist and reports honestly until then.
- **Continuous monitoring**: saved searches re-run on a schedule; a parcel entering or leaving Tier 1, or a watched site whose readiness or verdict moved, becomes an alert (`monitor.py`).

## The next twelve months

1. **Five paid design partners** (two data-center, one industrial, one residential, one land) on Pilot terms in exchange for recorded outcomes and a quarterly "money saved" number: diligence not spent on sites Acre marked NO-GO, weeks saved to a short list, sites found that the partner's broker network had not surfaced.
2. **Measure money saved** on every project: the portal's pipeline already records what died and why; the report is a query.
3. **Train the score on outcomes** once 200 decisions exist (`outcomes.py --fit`); publish leave-one-project-out accuracy beside the base rate, never a probability without its sample.
4. **Remove founder dependency**: every pass, index build, export, memo and monitor is a documented command (`platform/RUN.md`); the county rules carry their sources and verification status; the portal bootstraps its own demo workspace. An operator with the README and a day can run the company's data plane.
5. **Data before datasets**: the next data work is the interchange (freeway-exit) stamp statewide — it is in two counties today and the funnel uses drive time elsewhere — and the roll-history depth for tenure; both are gaps in coverage of fields the customers already ask for, not new layers.

## Goal metrics for 2028

| Metric | 2026 (now) | 2027 | 2028 |
|---|---|---|---|
| Paying customers | 0 (demo workspace) | 5 design partners → 10 | 20 |
| ARR | — | $0.5–1.0M | $2.0M+ |
| Recorded outcomes | 0 | 200 (the model fits) | 1,000+ |
| Counties with rules encoded | 254 of 254 (151 from a county or district instrument; 6 on a reported figure; 97 at the 30 TAC 285.4 state floor, county order unread) | 200 read from an instrument | 254 read |
| Parcels under monitoring | — | every Tier 1 in every saved search | plus every live pipeline site |
| Memos generated | — | 2,000 | 10,000 |
| Founder-only steps | 0 documented gaps | 0 | 0 |

## What this plan does not claim

- No site is promised power or water. The engine says who must answer and what to ask.
- Texas is a non-disclosure state: without a licensed feed, price figures are assessed comparisons and the memo says so.
- The success probability stays "not yet calibrated" until 200 outcomes exist, whatever a pilot fit says.
- Owner names, mailing addresses, situs and legal descriptions never leave the licensed county files; the portal serves ownership flags only.
