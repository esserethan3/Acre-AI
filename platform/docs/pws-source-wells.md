# A water system's own wells, and TWDB's record of the same holes

`platform/bulk/build_pws_source_wells.py` joins TCEQ's mapped public water
system source wells to TWDB's groundwater database and writes
`data/water/pws_source_wells.json`. `platform/etl/pwswells.py` reads it at
render time onto the water-system line.

    python3 platform/bulk/build_pws_source_wells.py

It fetches nothing. Both halves were already held; what was missing was the
link, and the check that the link is real.

## The join is an identifier, published by the other agency

TCEQ's source inventory carries a `STATE_WELL_NUMBER` field on its mapped
wells. That is TWDB's own key for the same physical well. The join is that
field against the key of `data/gwdb/wells.parquet`. **No system, well or
aquifer is matched by name anywhere in this path.**

| | wells | systems |
|---|---:|---:|
| in TCEQ's mapped source inventory | 18,595 | 6,207 |
| with at least one **well** source (the denominator) | — | 5,979 |
| naming a state well number | 10,685 (57.5%) | 3,315 (55.4%) |
| resolving in TWDB's database | 10,545 records / 10,479 of 10,618 distinct numbers (98.7%) | 3,268 (54.7%) |

A surface-water system has no source wells and is **not** a gap, which is why
the denominator is systems with a well source rather than all 6,207.

The 139 numbers that do not resolve are kept and counted: a number TWDB has
retired or never held is a fact about the record, not a row to drop. 72 numbers
are not seven characters; zero-padding them resolves exactly **2**, so they are
reported as malformed rather than padded into a match.

## And it is corroborated by evidence outside the identifier

Running the check rather than trusting the field is the point. Both agencies
publish a depth and a coordinate for these wells, independently:

| Depth, where both agencies give one (10,346 wells) | |
|---|---:|
| identical (within 1 ft) | 8,181 — **79.1%** |
| within 10 ft | 9,083 — 87.8% |
| within 50 ft | 9,769 — 94.4% |
| median difference | **0 ft** (p90 19 ft) |

| Coordinates, where both give one (10,545 wells) | |
|---|---:|
| median separation | **29 m** (p90 236 m) |
| within 1 km | 97.1% |

Two agencies describing the same holes in the ground. **Where they disagree the
store keeps both figures with the agency that published each** — nothing is
averaged, nothing is dropped, and the clause says how many wells disagree by
more than 50 ft. A disagreement about a well's depth is information about the
record.

## The day a well was drilled

TCEQ's `DRILL_DATE` is text, YYYYMMDD. Until 2026-12-30 `build_pws_sources.py`
read it as milliseconds since 1970, so 16,159 of the 18,595 wells carried
1970-01-01, 2,288 more 1970-01-02, and the site told nearly every public
supply well in Texas as "drilled 1970". The builder now reads the text, and
only as far as it is known ("19720200" is February 1972, "99999999" is no
date). TCEQ's map server is on hold (its robots.txt asks programs to stay
away), so its own days come back with the next permitted reading; until then
`python3 platform/bulk/build_pws_sources.py --kept` keeps TCEQ's rows as read
on 2026-09-18 without the false days.

TWDB dates 6,358 of the 10,545 wells it also holds. The clause below tells how
old a system's operational wells are from those dates. The line on the
*nearest* mapped source takes TWDB's day for a single well only where the two
agencies put that well within 1 km of each other (6,190 wells), and says whose
record it is: "drilled 1951 by TWDB's record of it".

## What arrives on the parcel report

The water-system line already named the provider whose service area holds the
centroid and what it operates from EPA's SDWIS inventory — and a facility count
is not a capacity. This adds what the provider's wells actually **are**:

> ; TCEQ maps 134 source wells for it, 133 of them coded operational, 89 reach
> TWDB's own record of the same well by the state well number TCEQ publishes;
> drilled to a median of 190 ft, deepest 625 ft; the 38 that TWDB dates were
> drilled from 1948 to 1983, half of them by 1971; in Edwards-Trinity Plateau,
> Ogallala, Pecos Valley; the deepest of those with a completion record is open
> to the aquifer at 342–378 ft, 405–546 ft and 1 more (screen); TWDB has
> measured the water level in 83 of them 552 times, most recently 85 ft below
> land surface on 2026-02-09 — where the system draws water, not a yield, not a
> capacity to serve and not a statement about water under this parcel

A system whose wells name no resolvable number says so at that length rather
than rendering nothing.

**Asked by the number as the areas write it.** TCEQ's layer of wells writes a
system's number bare (1010013); TWDB's service areas and SDWIS write TX1010013.
Until 2026-12-30 the clause was asked for under the second and kept under the
first, so not one of the 4,590 service areas was told of its system's own
wells. Now 3,706 are (884 systems have no mapped well). `test_etl.py` holds every
clause of the water-system line to the ids that the service areas carry.

## Two distinctions the clause will not collapse

**An abandoned well is not supply.** TCEQ's own status code travels with every
well; operational wells are counted apart from the rest and the two are never
summed. Where *no* operational well resolves, the retired ones are still
evidence about the aquifer there and are reported — with the sentence "none of
them coded operational, so what follows describes wells that are not in
service", because a median depth over abandoned wells read as a system's supply
is exactly the confusion this module exists to prevent.

**A source well is not a yield.** It is where a system draws water. It is not a
capacity to serve and not a statement about water under the parcel being read. A
system's well being 900 ft deep says what that system had to drill — evidence
about the aquifer there, never a quote for a new well on any tract.

## Status codes

The counts are carried through as TCEQ publishes them. Only the codes whose
meaning TCEQ's own layer documentation states are glossed (`O` operational,
`A` abandoned, `P` proposed, `E` emergency); a code that is not glossed is
reported as the bare code rather than guessed at.
