# Who is certificated to serve this parcel

`platform/etl/ccnprovider.py` — read into the `utilities` site line

The CCN overlay stamps the holder's name and the CCN number on every parcel it
reaches, and the utilities line named the holder. Nothing said anything **about**
the holder. This reads the PUC's own register of water and sewer investor-owned
utilities on the **CCN number** — an identifier the parcel already carries — and
never on a name.

## Five reads, because the distinctions matter

| read | meaning |
|---|---|
| `CERTIFICATED_IOU` | the CCN number resolves to a PUC rate-regulated investor-owned utility |
| `CERTIFICATED_NOT_IOU` | a CCN number is held and is not in the investor-owned register — a city, water supply corporation or district, which sets its own rates |
| `CERTIFICATED_NO_NUMBER` | a holder is named and no CCN number is stamped, so nothing resolves on an identifier — and it is not resolved on a name |
| `NOT_CERTIFICATED` | nobody is obliged to serve this ground |
| `UNKNOWN` | the CCN overlay has not run on this parcel |

`NOT_CERTIFICATED` and `UNKNOWN` are deliberately different. One is a finding
about the land — no provider is obliged to serve it, so the project is a well or
a plant of its own, an extension a provider agrees to build, or annexation into
a certificated area. The other is a gap in our own coverage.

`CERTIFICATED_NOT_IOU` is informative rather than silent because the PUC register
**is the population of investor-owned utilities**, not a sample of them. Absence
from it means the holder is a city, a WSC or a district — so its rates and its
extension policy come from a council or a board, not from the Commission. That is
the first thing a developer needs and the last thing a boundary can tell them.

## Measured, Llano County

| read | parcels |
|---|---:|
| `CERTIFICATED_NOT_IOU` | 21,599 |
| `NOT_CERTIFICATED` | 9,876 |
| `CERTIFICATED_IOU` | 3,346 |
| `UNKNOWN` | 2,743 |
| Records where the two sources name the CCN differently | **0** |

## Conflicts are kept, not resolved

The service-area layer and the PUC register can name the **same CCN number**
differently — a utility sold, renamed, or trading under another name. That is two
sources disagreeing about one identifier, and neither is automatically the later
one. The read reports both names as a `name_disagreement` and the rendered line
says `NAMES DISAGREE`; the register's name never overwrites the layer's.

Comparison is on a normalised form, so punctuation and spacing differences in the
same name (`CSWR-TEXAS…` against `CSWR- TEXAS…`) are not a disagreement. The
register's `utility_name`, `responsible_organization` and every `dba_name` all
count as agreement.

On real Llano data no CCN disagreed, so this path is exercised by the suite and
did not fire on the county.

## Two certificates over one tract

Certificated areas overlap. In the PUC's layers held here, 586 pairs of water certificates overlap by an acre or more,
over 563,592 acres of the 38.0 million certificated, and 62 pairs of sewer certificates over 82,877 of 8.6 million
(measured 2026-12-25, each acre once). 135 and 10 of those pairs have an investor-owned holder, whose rates the
Commission sets. The overlay joins what covers a tract's middle by `" | "` (`ccn_bulk.py`), the holders in one order
and the numbers in another, so the first name need not go with the first number.

`parts()` takes a stamp apart and `reads()` answers for each number by itself. A number is given a holder where the
register, or the relationship table below, names one of the two under it, or where one of each is left. The utility's
own name is tried first: the organisation answerable for it can hold the other certificate. Where nothing places a
number, the line says that it is held by one or the other. The lines, the scores' reasons, the letters, the costs and
the entitlement steps name two holders as two, and each gets its own will-serve letter: each holds a certificate over
the tract's middle, and the other's answer is not its own. Where both have answered, the larger commitment is counted
and both are told. A big city's bar on an expedited release is said of the certificate that the city or its utility
holds, and not of the other.

Until 2026-12-25 the joined numbers were looked up as one. No register holds "10762 | 10772", so both holders were
said to set their own rates where the Commission sets them for one or both; no water system was said to overlap
either; and a provider's documented charges and its district were left out.

## The unresolved relationship, recorded rather than invented

This repo already holds SDWIS records for public water systems — connections,
population served, compliance, enforcement, lead and copper, site visits — and
the TWDB water-loss audits. All are keyed by **PWS identifier**. A parcel reaches
a **CCN number**.

**No CCN-to-PWS crosswalk is published that this box can reach.** Searched
2026-09-21: the Texas open data portal carries the PUC's investor-owned register
(`auk8-env9`) and no CCN/PWS mapping. **Corrected 2026-09-29:** the earlier
version of this page said TCEQ's Water Utility Database carries both
identifiers. TCEQ's own guidance
(`viewplaninst.pdf`) says that when the utility programs transferred to the
PUC on 1 September 2014, "Information concerning CCN and rates information has
been removed and iWUD has been restructured and renamed the Water Districts
Database". The CCN record has been the PUC's since then, and the PUC publishes
it (its CCN mapping data on `ftp.puc.texas.gov`, read 2026-09-23; its
investor-owned register) with no PWS id. The prepared TCEQ letter was withdrawn
and replaced by `records_requests/water/puct_ccn_pws_identifiers_request.txt`,
addressed to the custodian; TCEQ's side (a CCN field on the SDWIS/State system
record, if held) stays in the SDWIS capacity letter. TCEQ's Drinking Water Watch
is decommissioned in favour of `dwv.tceq.texas.gov`, a single-page application
whose backend is not a public export route.

**Districts are the exception (added 2026-09-30).** The Water Districts
Database kept one thing the transfer did not remove: a district's record
lists the public water systems it operates, each with its CCN, and the
district's own certificates. `build_district_registry.py` reads the record of
every active or inactive district TCEQ lists in the six pilot counties
(126; in each county the same number as TCEQ's District Count Report) and
judges each pair on identifiers; the accepted pairs are VERIFIED rows in the
relationship table and the utilities and water-system lines say them
("VERIFIED by TCEQ's Water Districts Database record for district 3419500").
Cities and investor-owned utilities have no district record, so for them
the pairing still waits on the PUC request.

So **no SDWIS record is attached to any parcel through a CCN**. Every read carries
`pws_link: "unresolved"` and the reason, naming what would resolve it — the
PUC's registry pairing, or the provider stating its own PWS id. Matching a CCN
holder's name to a water system's name would be exactly the join this repo does
not make.

**What IS held, as evidence: the provider relationship table**
(`platform/bulk/build_provider_links.py` → `data/water/provider_links.json`,
read by `platform/etl/providerlinks.py`). Every CCN whose certificated area
overlaps a system's reported service area (TWDB's provisional boundaries) is a
**CANDIDATE** row carrying the share of each area inside the other, the shape
of the overlap (coincident; one enveloped by the other; partial) and whether the
two records' names agree — recorded as a witness, never as the basis. Polygons
are dissolved by identifier first, so a certificate granted as fourteen bounded
areas meets a system once. On 2026-09-29: 1,874 CCN numbers, 1,757 with at
least one candidate, 117 with none; 2,040 of the 4,733 CCN–system pairs are
coincident drawings and 1,463 pairs agree on the name. The **VERIFIED** rows
are the 324 CCNs the PUC's own register lists under the number the CCN layer
carries (an identifier the PUC published), and whatever a records response
establishes: `platform/etl/import_provider_links.py` accepts a response row on
identifiers only, holds a row whose identifier is not yet in a held layer as
unresolved, rejects name-only rows, writes on an accepted row any contradiction
with a coincident boundary candidate, and hands off to the builder. The
utilities line prints the candidates as "candidate water systems by boundary
overlap … — candidates, unverified" and says what would verify them; the
water-system line does the same from the system's side; the planning-area line
does it for the plan entity. Wastewater permits carry a permittee name and no
CCN or PWS id, so no permit is linked to anything, and the table's meta says so.

## What the register does not carry

Its own metadata says it, and the sentence travels with every read:

> no rate, no tariff sheet, no connection or impact fee, no extension policy and
> no capacity figure — the register says who is regulated, not what they charge
> or whether they will serve.

And the utilities line keeps the caveat it already carried: **a CCN is an
obligation to serve within a certificated area; it is not a main at the fence,
not capacity, and not a will-serve.**

## Source

Public Utility Commission of Texas — Water and Sewer Investor-Owned Utilities,
via the Texas open data portal (`auk8-env9`), read 2026-09-17. 462 utilities,
131 counties named. Contact fields in the feed (individual name, email, phone,
official address) are excluded by the builder and are not read here.
