# The design-partner packet

What a first customer gets, what they give back, and the twenty minutes that
sells it. Five design partners — two data-center, one industrial, one
master-planned residential, one land investor — on Pilot terms.

## The demo, in twenty minutes

Bring the site the prospect is already working on. Everything below runs
live against every parcel in Texas; nothing is staged.

| Minute | What happens on screen | What it proves |
|---|---|---|
| 0–2 | Sign in. Home: "What are you trying to find?" Type the prospect's own criteria in their words. | The product speaks their language, not GIS. |
| 2–5 | AI Search: the funnel — 12,122,481 analysed → meet the hard requirements → qualified → Tier 1 — in a second or two. Read the chips back: this is what Acre understood; this is what it did not read. | Honesty about the reading, speed of the screen. |
| 5–11 | Open the #1 site. The Acre Score, the verdict and its reasons; Power (transmission, substation, the county's queue and signed agreements, the planned project); Water (aquifer, district and its production cap on this acreage against the volume asked, wells, CCN); Development (flood, floodway, wetlands, slope, soils, protected land); Transportation; Commercial (owner flags, tenure, growth). Point at the three tiers: verified fact with its source, Acre estimate, requires confirmation. | Every number carries its provenance; Acre promises neither power nor water. |
| 11–14 | Open the prospect's own site by county and parcel number. Compare it with the #1 site side by side. | Acre against what their consultants told them. |
| 14–17 | Generate Report. The sixteen-section memo in under a second; the share link; the PDF. Outstanding diligence and next actions read aloud. | The $5,000 memo, in the time it took to say so. |
| 17–20 | Add Tier 1 to a project. Move one site to "contacted" and one to "rejected" with a reason. Save the search with monitoring on. | The pipeline, the outcomes, the alerts — the part nobody else has. |

Fallbacks: if the prospect's county is one of the four without a 2019 roll, the tenure row says so; if their site lies in a district without an encoded cap, the water row says "not yet encoded" and names the district. Never talk past a missing row — the honesty is the pitch.

## Pilot terms (from the company plan)

| | |
|---|---|
| Term | 90 days |
| Scope | one workspace, one project, unlimited searches and memos, monitoring on |
| Price | $15–25k, credited against the first year of Professional or Enterprise |
| In return | every recommended site's outcome recorded in the pipeline with its reason; one 30-minute review a month; permission to publish the money-saved number without the partner's name |
| Data | the partner's own criteria and outcomes stay in their workspace; Acre keeps the de-identified outcome rows for the model |
| What Acre does not promise | power, water, a permit, a price — the memo says who must confirm each |

## The quarterly number

`money saved = diligence not spent on sites Acre marked NO-GO or the partner rejected at "viewed" + (weeks to a short list before Acre − weeks with Acre) × the partner's weekly cost of a site search + sites found that the partner's brokers had not surfaced × the partner's finder's fee equivalent`

Each term comes from the pipeline: rejections at "viewed" with a reason, the dates on stage changes, and sites whose first event is a search. The partner supplies its own unit costs once; the sheet does the rest.

## The outcome sheet (what `outcomes.py --csv` exports)

| Column | Meaning |
|---|---|
| county, apn | the site |
| use, load_mw, water_afy, acres | the target it was recommended against |
| readiness, verdict, power … land | the components at recommendation (the snapshot, never the re-score) |
| stage, reason, added, decided | where it went and why |
| outcome | 1 = reached LOI, diligence or closed; 0 = rejected |

At 200 outcomes across the partners, `outcomes.py --fit` reports leave-one-out and leave-one-project-out accuracy beside the base rate and writes the model only if it beats it. Until then the portal says "not yet calibrated".

## Before the first demo

- Deploy: `platform/docs/deploy.md` (one VM, Caddy for HTTPS, nightly backup).
- Create the workspace: `python3 platform/portal/app.py --create-workspace "Partner" --admin cto@partner.com`.
- Set the workspace defaults (use, MW, acre-feet) to the partner's target so a search that names no use is screened against it.
- Rehearse the twenty minutes once with the partner's real county.
