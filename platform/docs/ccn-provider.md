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

## The unresolved relationship, recorded rather than invented

This repo already holds SDWIS records for public water systems — connections,
population served, compliance, enforcement, lead and copper, site visits — and
the TWDB water-loss audits. All are keyed by **PWS identifier**. A parcel reaches
a **CCN number**.

**No CCN-to-PWS crosswalk is published that this box can reach.** Searched
2026-09-21: the Texas open data portal carries the PUC's investor-owned register
(`auk8-env9`) and no CCN/PWS mapping. TCEQ's Water Utility Database carries both
identifiers and sits behind the Drinking Water Watch viewer that this programme
already records as unreachable from here.

So **no SDWIS record is attached to any parcel through a CCN**. Every read carries
`pws_link: "unresolved"` and the reason, naming what would resolve it — that
crosswalk, or the provider stating its own PWS id. Matching a CCN holder's name to
a water system's name would be exactly the join this repo does not make.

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
