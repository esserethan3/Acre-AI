# Estimated usable acreage

`platform/portal/geometry.py` — `CONSTRAINT_CLASS`, `PROFILES`, `measure()`

`net_developable_acres` subtracted the floodway, the 1% floodplain, mapped
wetlands, steep ground and the corridors, all the same way. That is one honest
number — the cautious screen — but it reads as though every one of them forbids
building, and only one of them does.

**A 1% floodplain is buildable** with fill, a CLOMR/LOMR and finished floor above
base flood. **An NWI wetland polygon is an inventory drawn from imagery**, not a
jurisdictional determination; a delineation may find nothing jurisdictional, and
a Section 404 permit can authorise fill. **Steep ground is gradeable.** Treating
all of them as prohibitions understates usable land, sometimes badly.

## Four classes, not two

| class | meaning | constraints |
|---|---|---|
| **hard** | building is forbidden, with the rule that forbids it | `floodway` — 44 CFR 60.3(d) forbids encroachment that raises base flood elevation; a pad here needs a no-rise certification that fill generally cannot support |
| **conditional** | a permit, a cost or a design change — not a ban | `sfha`, `x500`, `wetlands`, `steep`, `transmission`, `pipelines` |
| **unresolved** | a recorded restriction whose location is not mapped | anything in `unresolved_restrictions` |
| **estimate** | an approximate study read where the regulatory map has none — listed, never subtracted or counted in any figure below | `ble1`, `ble02` — FEMA's Base Level Engineering 1% and 0.2% floodplains, only on ground FEMA's zones leave unmapped (`water-evidence.md`) |

Every constraint carries its `constraint_class` and the `class_basis` that
justifies it, so a classification can be argued with rather than assumed.

An **unresolved** restriction is never drawn and never subtracted. It stays
visible in `unresolved_restrictions` so it is neither lost nor placed somewhere
the document does not support.

## The acreage, without double counting

Every figure is a union, so overlapping constraints are counted once:

| field | meaning |
|---|---|
| `gross_acres` | the outline's own area |
| `hard_excluded_acres` | the union of hard constraints inside the parcel |
| `conditional_acres` | the union of conditional constraints **beyond** the hard ones |
| `combined_constraint_acres` | the union of both — `hard + conditional` by construction |
| `unconstrained_acres` | `gross − combined` |

Per-constraint rows also carry `acres` (its own footprint) and `added_acres`
(what it contributed beyond the constraints already counted), so a reader can see
where the overlaps are.

## Project profiles

Hard exclusions come out for every project. Which **conditional** constraints a
project treats as unusable is the project's call:

| profile | treats as unusable | why |
|---|---|---|
| `screening_default` | every conditional constraint | the cautious screen — reproduces `net_developable_acres` exactly |
| `data_center` | sfha, wetlands, steep, transmission, pipelines | a hyperscale pad does not sit in a mapped floodplain or a wetland and wants flat ground |
| `industrial` | sfha, wetlands, transmission, pipelines | grading is in the budget; floodplain and wetlands are not |
| `solar` | wetlands, transmission, pipelines | panels tolerate slope and are routinely built on floodplain ground; racking does not sit in a wetland or under a transmission line |

Each profile reports `estimated_usable_acres`, `excluded_acres`,
`largest_contiguous_acres`, `pieces`, `treated_as_unusable` and
`conditional_kept`.

On the suite's 1,046-acre reference tract — a floodway strip, a wider SFHA strip
over it, a wetland and a 138 kV crossing:

| | acres |
|---|---:|
| Gross | 1,046.0 |
| Hard exclusion (floodway) | 56.6 |
| Conditional, beyond hard | 185.9 |
| No mapped constraint at all | 803.5 |
| `screening_default` / `data_center` / `industrial` usable | 831.8 (largest contiguous 417.5) |
| `solar` usable | **963.9** (largest contiguous 483.6) |

The 132-acre difference is entirely the floodplain, which solar can use and a
data centre will not. Under the old single number both projects saw 831.8.

`screening_default` reproduces `net_developable_acres` to the hundredth, so
nothing downstream changed — the pad generator, the budget cap and the
development read all read the same figure they did before.

## What is recorded with every calculation

`thresholds` (the 15% grade screen, the 10 m DEM resolution, the simplification
tolerance, and a note that these are screening choices), `calculated` (the date),
`unmeasured` (the layers that did not answer on this look), and `basis` (the
outline's source and the projection — a local azimuthal equidistant fit, so areas
are metric rather than degrees).

## What this is not

> **ESTIMATED USABLE ACREAGE under the stated screening assumptions — not
> surveyed acreage, not an engineering determination, and not an approval. A
> conditional constraint is a permit, a cost or a design change, not a
> prohibition; the profile says which ones that project treats as unusable.**

That label travels with the figure into the report. Beyond it: the outline is the
appraisal district's drawing, the wetlands are an inventory, the flood zones are
FEMA's map, the easement widths are typical grants rather than the recorded
instruments, and none of the figures subtract setbacks, detention, internal roads
or a buffer a jurisdiction may require — the pad generator and the site concept
take those.
