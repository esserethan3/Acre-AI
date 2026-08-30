# Ordinance research queue

**219 counties** score on statutory floors only, holding **47,509 value leads** — 87% of the statewide total. The top **32** hold half of them.

Each needs one thing: a `lot_size_rules` entry in `county_rules.yaml` with a value, the water strategies it binds, and provenance carrying the primary source URL and the date it was read.

There is no bulk source for the NUMBER. Municode carries 337 Texas clients and zero counties; American Legal and eCode360 refuse automated access; county domains rot and search returns superseded editions. This is document research, and the only lever is order.

There **is** a bulk source for a narrower question: whether a county has any local septic instrument at all. 30 TAC 285.10 makes a county an OSSF *authorized agent* only after TCEQ approves its order, and TCEQ publishes the register. Of the counties below, **162** hold their own approved order and **57** do not.

Read the column carefully, because the two values do not carry equal weight. **30 TAC only** settles the septic question: no local instrument exists, so 285.4's half-acre and one-acre figures are the operative law, and the only way left to raise a lot-size floor there is the county's ch. 232 subdivision regulations. **Own order** settles nothing — TCEQ publishes a model order precisely so a county can adopt Chapter 285 verbatim, and most do. It marks a county where a stricter rule *can* live, not one where it does.

Parker is the caution. Parker is an authorized agent, but its one-acre floor is written in its **subdivision regulations**, not its septic order — so agent status did not even predict which document to read, only that a deviation was plausible.

> **Name collisions cost more than a wasted search.** Harris, Cherokee, Cameron, Montgomery and Jasper are all also counties in Georgia, North Carolina or elsewhere, and general search puts those results first — Cherokee County GA even publishes an OSSF lot-size table that looks exactly like what this queue wants. Confirm the host is a Texas county domain before reading a number off a page.

| # | county | leads | cumulative | septic rule can come from | groundwater district |
|--:|---|--:|--:|---|---|
| 1 | Brazoria **[blocked]** | 1,294 | 3% | own order | Brazoria County Groundwater Conservation District |
| 2 | Kerr **[blocked]** | 1,245 | 5% | own order | Headwaters Groundwater Conservation District |
| 3 | Cherokee **[blocked]** | 1,085 | 8% | own order | Neches & Trinity Valleys Groundwater Conservation District |
| 4 | Harrison **[blocked]** | 1,036 | 10% | own order | NONE |
| 5 | Henderson **[blocked]** | 875 | 12% | own order | Neches & Trinity Valleys Groundwater Conservation District |
| 6 | Hunt **[blocked]** | 869 | 13% | own order | NONE |
| 7 | Hardin **[blocked]** | 849 | 15% | **30 TAC only** | Southeast Texas Groundwater Conservation District |
| 8 | Victoria | 813 | 17% | own order | Victoria County Groundwater Conservation District |
| 9 | Kaufman | 812 | 19% | own order | NONE |
| 10 | Webb | 811 | 20% | own order | NONE |
| 11 | Lamar | 766 | 22% | own order | NONE |
| 12 | Uvalde | 758 | 24% | own order | Uvalde County Underground Water Conservation District |
| 13 | Navarro | 729 | 25% | own order | NONE |
| 14 | Denton | 707 | 27% | own order | North Texas Groundwater Conservation District |
| 15 | Tom Green | 694 | 28% | own order | NONE |
| 16 | Jones | 690 | 30% | own order | NONE |
| 17 | Angelina | 688 | 31% | **30 TAC only** | Pineywoods Groundwater Conservation District |
| 18 | Wharton | 683 | 32% | own order | Coastal Bend Groundwater Conservation District |
| 19 | Bastrop | 676 | 34% | own order | Lost Pines Groundwater Conservation District |
| 20 | Erath | 651 | 35% | own order | Middle Trinity Groundwater Conservation District |
| 21 | Bowie | 643 | 37% | own order | NONE |
| 22 | Brazos | 633 | 38% | own order | Brazos Valley Groundwater Conservation District |
| 23 | Gaines | 629 | 39% | own order | Llano Estacado Underground Water Conservation District |
| 24 | Upshur | 625 | 41% | own order | NONE |
| 25 | Walker | 618 | 42% | own order | Bluebonnet Groundwater Conservation District |
| 26 | Fannin | 591 | 43% | own order | Red River Groundwater Conservation District |
| 27 | Hill | 584 | 44% | own order | Prairielands Groundwater Conservation District |
| 28 | Jasper | 582 | 46% | **30 TAC only** | Southeast Texas Groundwater Conservation District |
| 29 | Coryell | 568 | 47% | own order | Middle Trinity Groundwater Conservation District |
| 30 | Lubbock | 566 | 48% | own order | High Plains Underground Water Conservation District No. 1 |
| 31 | Bee | 562 | 49% | own order | Bee Groundwater Conservation District |
| 32 | Jefferson | 560 | 50% | own order | NONE |
| 33 | Nueces | 555 | 51% | own order | Corpus Christi Aquifer Storage & Recovery Conservation District |
| 34 | Cooke | 544 | 53% | own order | North Texas Groundwater Conservation District |
| 35 | Cass | 522 | 54% | own order | NONE |
| 36 | Wichita | 520 | 55% | own order | NONE |
| 37 | Gregg | 505 | 56% | own order | NONE |
| 38 | Austin | 503 | 57% | own order | Bluebonnet Groundwater Conservation District |
| 39 | Falls | 496 | 58% | own order | NONE |
| 40 | Polk | 491 | 59% | own order | Lower  Trinity Groundwater Conservation District |

## Blocked — need a normal browser

**5 of these have an archived copy.** The Wayback availability API answers from here but its content endpoint returns 403, so the snapshot URLs are recorded rather than read — open them in a browser and the document is right there, no hunting.

- **Bell-Clearwater** (992 leads) — Bell County's OSSF local order delegates every well-water subdivision's lot minimum to Clearwater UWCD, and Clearwater's District Rules cannot be fetched from this environment: staging.cuwcd.org returns 409 for CUWCD-DistrictRules.pdf and cuwcd.org/pdf/ 404s. Bell is ENCODED at the delegation clause's own floor (285.4's one acre) — this is not a blocked county, it is a blocked NUMBER inside a scored one. _Next:_ fetch the District Rules from cuwcd.org with a normal browser, or call the district at 254-933-0120 and ask for the minimum lot size for a subdivision on individual wells
- **Brazoria** (1,294 leads) — brazoriacountytx.gov returns 403 to every tool and every path tried — plain fetch, browser user-agent, WebFetch, /home/showdocument?id=, /home/showpublisheddocument?id=, and the department pages themselves. This is a WAF refusing the datacenter range, not a missing document; the site is live and search indexes it fine. _Next:_ open brazoriacountytx.gov/departments/engineering/development from a normal browser and pull the Subdivision Regulations and the Small Subdivision policy; or call Engineering at 979-864-1265 / Environmental Health at 979-864-1600. If the county turns out to add nothing to 285.4, encode it the way Cameron and Harris are encoded
- **Cherokee** (1,085 leads) — Cherokee County publishes no regulations online at all — co.cherokee.tx.us is a legacy OpenCMS site whose entire document library is one ROW-dig application form, and the health department's own site (cctxphd.org) is a 719-byte stub. cherokeecountytx.gov does not resolve. _Next:_ request the OSSF order and any subdivision regulations from the County Clerk in Rusk (903-683-5478) or Cherokee County Public Health, 1502 S Bolton St, Jacksonville (903-586-6191). TCEQ Region 05 Tyler holds the approved order on file
  - _Archived copy:_ http://web.archive.org/web/20260601162353/http://www.co.cherokee.tx.us/ips/cms/index.html — only the site index was ever archived, which matches the finding that Cherokee publishes no regulations at all — the archive has nothing to offer here
- **Grayson-RedRiver** (774 leads) — Red River GCD covers Grayson and Fannin and its site is unreachable from this environment — redrivergcd.org resets the connection, and the older redrivergcd.org/district-information.html does not respond. Only a 2017 management plan is mirrored at TWDB, which is not a rules document. Grayson is ENCODED at its county figure (1.0/1.0); this is a blocked NUMBER inside a scored county, like Bell-Clearwater. _Next:_ fetch the District Rules from redrivergcd.org with a normal browser, or call the district at 903-786-3340 (5100 Airport Drive, Denison) and ask whether a minimum tract size applies to a new domestic well
- **Hardin** (849 leads) — the 2024 Hardin County Subdivision Manual is indexed at co.hardin.tx.us/upload/page/3714/HARDIN COUNTY SUBDIVISION MANUAL 2024-2.pdf and 404s to every form tried; the county's own /page/Subdivisions exposes no link to it, and the hardincountytx.gov mirror resets the connection. _Next:_ find the Subdivision Manual's live path from a normal browser, or ask Hardin County Development / the County Judge in Kountze. If the Manual sets no lot-area minimum, Hardin encodes at 0.5/1.0 with the TCEQ register as the septic-side citation — the Taylor and Van Zandt shape, but stronger, because those two DO have local orders that were never read
  - _Archived copy:_ http://web.archive.org/web/20241201122225/https://www.co.hardin.tx.us/upload/page/3714/HARDIN%20COUNTY%20SUBDIVISION%20MANUAL%202024-2.pdf — captured 2024-12-01, the 2024 Subdivision Manual itself. With Hardin already established as a non-agent county (no local OSSF order), this one snapshot would close the county
- **Harrison** (1,036 leads) — harrisoncountytexas.gov links its own Subdivision Regulations at /upload/page/11907/SubdivisionRegulations.pdf, which returns 404 — the page advertises a document the site no longer serves. Nothing else on the county site carries a lot-size rule; the only other PDF is an HCEH application form. _Next:_ ask Harrison County Environmental Health (200 W. Houston St, Marshall) or the County Engineer for the current Land Development / Subdivision Regulations. Harrison is a TCEQ authorized agent, so an OSSF order exists too
  - _Archived copy:_ http://web.archive.org/web/20250421224428/https://www.harrisoncountytexas.gov/upload/page/11907/SubdivisionRegulations.pdf — captured 2025-04-21, i.e. AFTER the county's own link started 404ing — this is very likely the document the site still advertises
- **Henderson** (875 leads) — henderson-county.com serves 'RULES AND REGULATIONS FOR NEW SUBDIVISIONS IN HENDERSON COUNTY, TEXAS' at /home/showpublisheddocument/8696/636670070988770000, which is indexed by search but returns 404 to every fetch tried (plain, browser user-agent, and both shortened forms). The site's own pages expose no crawlable link to it. _Next:_ open the showpublisheddocument URL in a normal browser, or ask Henderson County Environmental Health / the County Judge's office in Athens. Henderson is a TCEQ authorized agent, so an OSSF order exists too; its district is Neches & Trinity Valleys GCD, which also covers Cherokee and is worth reading once for both
  - _Archived copy:_ http://web.archive.org/web/20260415043257/https://www.henderson-county.com/home/showpublisheddocument/8696/636670070988770000 — the exact document, captured 2026-04-15 — the most recent snapshot of any of these
- **Hunt** (869 leads) — huntcounty.net has retired the /upload/page/8881/ and /upload/page/10268/ directories that held 'Hunt County Subdivision Regulations' and 'Hunt County Subdivision and Land Development Regulations Adopted' — both 404 now, while /upload/page/0118/ (septic forms) still serves. The county's own pages expose no crawlable link to the regulations, and /page/hunt.Subdivision returns 403. _Next:_ ask Hunt County Permits/Development at 2500 Lee Street Room 107, Greenville, for the current Subdivision and Land Development Regulations, or find the new upload path from a normal browser. Hunt is a TCEQ authorized agent; no groundwater district covers it
  - _Archived copy:_ http://web.archive.org/web/20201002002542/http://www.huntcounty.net/upload/page/8881/docs/Subdivision%20Regulations.pdf — captured 2020-10-02, so it predates the 'one (1) acre of useable surface area' quote the current index carries; read it for the structure and confirm the figure against a live copy
- **Kerr** (1,245 leads) — co.kerr.tx.us no longer resolves; the current regulations (adopted 2022-11-28, effective 2023-01-01) live on legacy.co.kerr.tx.us which returns 503. _Next:_ fetch 2023-02-13_Subdivision_Regulations_2022-11-28.pdf from a normal browser

_...and 179 more, holding 19,481 leads._
