# Ordinance research queue

**222 counties** score on statutory floors only, holding **50,439 value leads** — 87% of the statewide total. The top **33** hold half of them.

Each needs one thing: a `lot_size_rules` entry in `county_rules.yaml` with a value, the water strategies it binds, and provenance carrying the primary source URL and the date it was read.

There is no bulk source for the NUMBER. Municode carries 337 Texas clients and zero counties; American Legal and eCode360 refuse automated access; county domains rot and search returns superseded editions. This is document research, and the only lever is order.

There **is** a bulk source for a narrower question: whether a county has any local septic instrument at all. 30 TAC 285.10 makes a county an OSSF *authorized agent* only after TCEQ approves its order, and TCEQ publishes the register. Of the counties below, **165** hold their own approved order and **57** do not.

Read the column carefully, because the two values do not carry equal weight. **30 TAC only** settles the septic question: no local instrument exists, so 285.4's half-acre and one-acre figures are the operative law, and the only way left to raise a lot-size floor there is the county's ch. 232 subdivision regulations. **Own order** settles nothing — TCEQ publishes a model order precisely so a county can adopt Chapter 285 verbatim, and most do. It marks a county where a stricter rule *can* live, not one where it does.

Parker is the caution. Parker is an authorized agent, but its one-acre floor is written in its **subdivision regulations**, not its septic order — so agent status did not even predict which document to read, only that a deviation was plausible.

> **Name collisions cost more than a wasted search.** Harris, Cherokee, Cameron, Montgomery and Jasper are all also counties in Georgia, North Carolina or elsewhere, and general search puts those results first — Cherokee County GA even publishes an OSSF lot-size table that looks exactly like what this queue wants. Confirm the host is a Texas county domain before reading a number off a page.

| # | county | leads | cumulative | septic rule can come from | groundwater district |
|--:|---|--:|--:|---|---|
| 1 | Brazoria **[blocked]** | 1,294 | 3% | own order | Brazoria County Groundwater Conservation District |
| 2 | Kerr **[blocked]** | 1,245 | 5% | own order | Headwaters Groundwater Conservation District |
| 3 | Cherokee **[blocked]** | 1,085 | 7% | own order | Neches & Trinity Valleys Groundwater Conservation District |
| 4 | Montague | 1,063 | 9% | own order | Upper Trinity Groundwater Conservation District |
| 5 | Harrison **[blocked]** | 1,036 | 11% | own order | NONE |
| 6 | Bexar | 1,016 | 13% | own order | Edwards Aquifer Authority |
| 7 | Henderson **[blocked]** | 875 | 15% | own order | Neches & Trinity Valleys Groundwater Conservation District |
| 8 | Hunt **[blocked]** | 869 | 17% | own order | NONE |
| 9 | Dallas | 851 | 19% | own order | NONE |
| 10 | Hardin | 849 | 20% | **30 TAC only** | Southeast Texas Groundwater Conservation District |
| 11 | Victoria | 813 | 22% | own order | Victoria County Groundwater Conservation District |
| 12 | Kaufman | 812 | 23% | own order | NONE |
| 13 | Webb | 811 | 25% | own order | NONE |
| 14 | Lamar | 766 | 27% | own order | NONE |
| 15 | Uvalde | 758 | 28% | own order | Uvalde County Underground Water Conservation District |
| 16 | Navarro | 729 | 29% | own order | NONE |
| 17 | Denton | 707 | 31% | own order | North Texas Groundwater Conservation District |
| 18 | Tom Green | 694 | 32% | own order | NONE |
| 19 | Jones | 690 | 34% | own order | NONE |
| 20 | Angelina | 688 | 35% | **30 TAC only** | Pineywoods Groundwater Conservation District |
| 21 | Wharton | 683 | 36% | own order | Coastal Bend Groundwater Conservation District |
| 22 | Bastrop | 676 | 38% | own order | Lost Pines Groundwater Conservation District |
| 23 | Erath | 651 | 39% | own order | Middle Trinity Groundwater Conservation District |
| 24 | Bowie | 643 | 40% | own order | NONE |
| 25 | Brazos | 633 | 42% | own order | Brazos Valley Groundwater Conservation District |
| 26 | Gaines | 629 | 43% | own order | Llano Estacado Underground Water Conservation District |
| 27 | Upshur | 625 | 44% | own order | NONE |
| 28 | Walker | 618 | 45% | own order | Bluebonnet Groundwater Conservation District |
| 29 | Fannin | 591 | 46% | own order | Red River Groundwater Conservation District |
| 30 | Hill | 584 | 48% | own order | Prairielands Groundwater Conservation District |
| 31 | Jasper | 582 | 49% | **30 TAC only** | Southeast Texas Groundwater Conservation District |
| 32 | Coryell | 568 | 50% | own order | Middle Trinity Groundwater Conservation District |
| 33 | Lubbock | 566 | 51% | own order | High Plains Underground Water Conservation District No. 1 |
| 34 | Bee | 562 | 52% | own order | Bee Groundwater Conservation District |
| 35 | Jefferson | 560 | 53% | own order | NONE |
| 36 | Nueces | 555 | 54% | own order | Corpus Christi Aquifer Storage & Recovery Conservation District |
| 37 | Cooke | 544 | 55% | own order | North Texas Groundwater Conservation District |
| 38 | Cass | 522 | 56% | own order | NONE |
| 39 | Wichita | 520 | 57% | own order | NONE |
| 40 | Gregg | 505 | 58% | own order | NONE |

## Blocked — need a normal browser

- **Bell-Clearwater** (992 leads) — Bell County's OSSF local order delegates every well-water subdivision's lot minimum to Clearwater UWCD, and Clearwater's District Rules cannot be fetched from this environment: staging.cuwcd.org returns 409 for CUWCD-DistrictRules.pdf and cuwcd.org/pdf/ 404s. Bell is ENCODED at the delegation clause's own floor (285.4's one acre) — this is not a blocked county, it is a blocked NUMBER inside a scored one. _Next:_ fetch the District Rules from cuwcd.org with a normal browser, or call the district at 254-933-0120 and ask for the minimum lot size for a subdivision on individual wells
- **Brazoria** (1,294 leads) — brazoriacountytx.gov returns 403 to this environment; the OSSF application form carries no lot-size rule. _Next:_ read the county's OSSF Order or Subdivision Regulations from a normal browser; if it adds nothing to 285.4, encode as Cameron
- **Cherokee** (1,085 leads) — Cherokee County publishes no regulations online at all — co.cherokee.tx.us is a legacy OpenCMS site whose entire document library is one ROW-dig application form, and the health department's own site (cctxphd.org) is a 719-byte stub. cherokeecountytx.gov does not resolve. _Next:_ request the OSSF order and any subdivision regulations from the County Clerk in Rusk (903-683-5478) or Cherokee County Public Health, 1502 S Bolton St, Jacksonville (903-586-6191). TCEQ Region 05 Tyler holds the approved order on file
- **Grayson-RedRiver** (774 leads) — Red River GCD covers Grayson and Fannin and its site is unreachable from this environment — redrivergcd.org resets the connection, and the older redrivergcd.org/district-information.html does not respond. Only a 2017 management plan is mirrored at TWDB, which is not a rules document. Grayson is ENCODED at its county figure (1.0/1.0); this is a blocked NUMBER inside a scored county, like Bell-Clearwater. _Next:_ fetch the District Rules from redrivergcd.org with a normal browser, or call the district at 903-786-3340 (5100 Airport Drive, Denison) and ask whether a minimum tract size applies to a new domestic well
- **Harrison** (1,036 leads) — harrisoncountytexas.gov links its own Subdivision Regulations at /upload/page/11907/SubdivisionRegulations.pdf, which returns 404 — the page advertises a document the site no longer serves. Nothing else on the county site carries a lot-size rule; the only other PDF is an HCEH application form. _Next:_ ask Harrison County Environmental Health (200 W. Houston St, Marshall) or the County Engineer for the current Land Development / Subdivision Regulations. Harrison is a TCEQ authorized agent, so an OSSF order exists too
- **Henderson** (875 leads) — henderson-county.com serves 'RULES AND REGULATIONS FOR NEW SUBDIVISIONS IN HENDERSON COUNTY, TEXAS' at /home/showpublisheddocument/8696/636670070988770000, which is indexed by search but returns 404 to every fetch tried (plain, browser user-agent, and both shortened forms). The site's own pages expose no crawlable link to it. _Next:_ open the showpublisheddocument URL in a normal browser, or ask Henderson County Environmental Health / the County Judge's office in Athens. Henderson is a TCEQ authorized agent, so an OSSF order exists too; its district is Neches & Trinity Valleys GCD, which also covers Cherokee and is worth reading once for both
- **Hunt** (869 leads) — huntcounty.net has retired the /upload/page/8881/ and /upload/page/10268/ directories that held 'Hunt County Subdivision Regulations' and 'Hunt County Subdivision and Land Development Regulations Adopted' — both 404 now, while /upload/page/0118/ (septic forms) still serves. The county's own pages expose no crawlable link to the regulations, and /page/hunt.Subdivision returns 403. _Next:_ ask Hunt County Permits/Development at 2500 Lee Street Room 107, Greenville, for the current Subdivision and Land Development Regulations, or find the new upload path from a normal browser. Hunt is a TCEQ authorized agent; no groundwater district covers it
- **Kerr** (1,245 leads) — co.kerr.tx.us no longer resolves; the current regulations (adopted 2022-11-28, effective 2023-01-01) live on legacy.co.kerr.tx.us which returns 503. _Next:_ fetch 2023-02-13_Subdivision_Regulations_2022-11-28.pdf from a normal browser

_...and 182 more, holding 20,971 leads._
