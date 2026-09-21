# Wastewater treatment capacity

`platform/etl/wwcapacity.py` · site line `wastewater_capacity`

Every wastewater line in this repo used to say what it was *not* — "no plant
capacity", "not spare capacity", "not a will-serve" — and none of them said what
it *was*. A developer asking "can this site get sewer?" got a distance to an
outfall. The permit's design flow and the plant's reported flow were both already
on disk; nothing put them side by side.

    wastewater capacity: largest treatment works within 10 mi: AUSTIN, CITY OF
    (NPDES TX0046981, administratively continued) 5.0 mi — design capacity 100 MGD
    — reported 55.908 MGD average over FY2025 — screening headroom 44.092 MGD;
    3 permitted POTWs within 10 mi; county-wide, 15 POTW permits in Travis County
    total 209.435 MGD of permitted design capacity across 13 with a design flow,
    reporting 104.035 MGD across 11.

## The five capacity concepts, in five fields

A reader who says "capacity" may mean any of five different things. They are kept
apart and never averaged into one number.

| field | what it is | source | this module |
|---|---|---|---|
| `design_capacity_mgd` | the flow the works was permitted for | EPA ICIS-NPDES `DESIGN_FLOW`, dated by the permit | **answers** |
| `permitted_limit_mgd` | the effluent limit actually in force on the average base at that outfall | the limit stated on the DMR record | **answers** |
| `reported_flow_mgd` | what the permittee reported, averaged over the monitoring periods of the newest **closed** federal fiscal year | EPA discharge monitoring reports | **answers** |
| `committed_demand_mgd` | flow already promised to connections not yet built | the provider's own commitment ledger | **always `None`** |
| `confirmed_available_mgd` | capacity a provider will commit to *this* site | a will-serve or capacity-commitment letter | **always `None`** |

The last two are not withheld out of caution — no public dataset carries them.
The module names the document that does, so a reader knows what to ask for
rather than being left to assume the silence means zero.

## Screening headroom is not available capacity

`screening_headroom_mgd` = design capacity − reported flow. It is published with
the four reasons it overstates what a project could actually get, and those
reasons travel with it into every rendering:

* committed but unbuilt demand is not subtracted;
* an annual mean is not a peak day, and wet-weather inflow is not in it;
* the collection system between the site and the works has its own capacity;
* a permit can be limited by something other than the flow limit on this outfall.

A negative headroom is reported as such — a works reporting **above** its design
flow has no headroom at all, and that is a finding, not a number to clamp at zero.

## The plausibility gate: refuse, never rescale

Measured across the 1,393 Texas POTW permits carrying both a design flow and a
reported flow:

| reported ÷ design | permits |
|---|---:|
| ≤ 1× | 1,352 |
| 1–3× | 27 |
| 3–10× | 3 |
| 10–100× | 7 |
| 100–1,000× | 3 |
| > 1,000× | 1 |

97% report at or under design, then a clean break. The worst case is **Brazos
ISD (TX0068713): 0.025 MGD permitted, 25,267.791 "MGD" reported** — that figure
is 1,010,712× the permit, which is the same number in gallons per day.

Above **10× design** a reported figure is **refused**: it is carried in
`reported_unreconciled_mgd` with the reason, excluded from the plant read and
from every county total, and **never rescaled**. Dividing by a million because
the number looks like gallons would be guessing a unit the source did not state,
and a guessed unit in a capacity figure is a wrong answer about a plant. Eleven
figures statewide fail the cap.

Below the cap a plant reporting *above* design is published, because an
overloaded works is a real and decision-relevant condition.

The gate is what makes the totals reconcile. Statewide, before it, reported flow
exceeded permitted design by 5.6×; after it, 206 counties carry **5,092 MGD of
permitted POTW design capacity reporting 2,268 MGD** — 45% utilisation, which is
a plausible figure for Texas municipal wastewater. The suite fails if statewide
reported flow ever rises above statewide design again.

## What is not inferred

**Nearness is not service.** A works three miles away with headroom may serve a
different CCN, a different city, or nothing outside its own lines. Distance is
reported as distance, and the line says which body answers the service question.

**No name is joined.** The only key between a mapped outfall and a permit is the
NPDES identifier. A permittee is never matched to a CCN holder by name, so the
parcel-to-provider link is left unresolved rather than guessed.

**The nearest outfall is usually the wrong plant.** The nearest discharge point
is often small or industrial; the works that could take a development's flow is
the biggest one in reach. Both are named, because they are usually not the same.

**A non-POTW permit is never offered as treatment capacity.** The POTW flag is
EPA's own field on the permit, not an inference from the permittee's name.

## An unresolved join does not suppress a valid finding

`county_capacity()` totals permitted POTW design and reported flow from the
outfall layer's own county attribute. It publishes whether or not any parcel
resolves to a provider, and it renders even for a record that carries a county
and no coordinates. A record with **neither** renders nothing — and a record with
no coordinates is told that no nearby-works search was run, rather than being
shown "none within 10 miles", which would be a measurement nobody made.

A sum over nothing is `None`, never `0.0`: a county whose POTWs filed no flow for
the headline year has an **unknown** reported total, and publishing zero would say
its plants discharge nothing.

## Coverage, as at 2026-09-21

| | |
|---|---:|
| Counties with a POTW capacity roll-up | 206 of 254 |
| POTW permits in the roll-up | 1,571 |
| Permitted design capacity | 5,092 MGD |
| Reported flow, newest closed fiscal year (FY2025) | 2,268 MGD |
| Reported figures refused by the plausibility cap | 11 |

The 48 counties without a roll-up have no POTW outfall in TCEQ's mapped layer —
in most of them there is no permitted municipal works to map, which is a finding
about the county rather than a gap in this read. A site there is on septic or on
a plant it would have to build, and that is what the absence means.

## Sources

* EPA ICIS-NPDES permits — `echo.epa.gov/files/echodownloads/npdes_downloads.zip`, extract `ICIS_PERMITS_TX.csv`, read 2026-09-16. 6,428 Texas permits, 3,603 with a design flow, 1,885 POTWs.
* EPA discharge monitoring reports — ECHO DMR summary, federal fiscal years 2024–2026, headline FY2025 (2024-10-01 to 2025-09-30), read 2026-09-16. Parameter 50050, flow in conduit or through treatment plant.
* TCEQ mapped outfalls — read 2026-09-16, 4,626 points carrying an NPDES id and a county.

Nothing here is a will-serve letter, a capacity commitment, or an engineering
determination that a project can be served.
