# The geological model: operators' filed tops, read and interpolated

## The evidence

Every W-2 and G-1 completion filing carries a formation record: the formations the hole passed and the depth of
each top, as the operator wrote them. The wells store keeps them (`forms`). They are not a geologist's log picks:
names vary, depths are as filed (true vertical depths on the current W-2; on an older filing, in a vertical hole,
the same thing), and a top is placed against sea level from the filing's elevation point.

## The crosswalk (`platform/subsurface/formations.py`)

A filed name is read by fixed patterns into one canonical unit, in a basin's own framework: Midland Basin (San
Andres, Grayburg, Glorieta, Clear Fork and its parts, Spraberry and its parts, Jo Mill, Dean, Wolfcamp A-D, the
Pennsylvanian, Mississippian, Woodford, Devonian, Fusselman, Ellenburger and the shallower Permian units) and the
Delaware Basin's own (Delaware Mountain Group, Bell, Cherry and Brushy Canyon, Avalon, First to Third Bone Spring,
its Wolfcamp). A Delaware name is never read in the Midland framework. A name no pattern reads is counted, never
shown and never guessed. The hierarchy (a unit's parent and system) and a display colour travel with each unit.

## Surfaces

A unit's top is interpolated from its picks only: at least six; inverse distance weighting (power 2) by default
(it never overshoots its data), a linear TIN on request; only inside the picks' convex hull (no extrapolation); a
pick more than 400 ft from what its neighbours predict (leave one out) is set aside and listed. Each surface states
its leave-one-out mean and RMS error. Kriging is not offered: a variogram fitted to a few dozen operator tops would
claim a precision they do not have. No fault is mapped in the held data; a surface crossing one is wrong there.

Around Section 70 (an 8-mile box, 365 wells read, 1,501 tops read, 24 names unread):

| Unit | Picks | Leave-one-out mean error |
|---|---|---|
| San Andres | 141 | 57 ft |
| Clear Fork | 63 | 21 ft |
| Spraberry | 162 | 28 ft |
| Lower Spraberry | 31 | 17 ft |
| Dean | 142 | 32 ft |
| Wolfcamp | 120 | 37 ft |
| Strawn | 42 | 45 ft |
| Mississippian | 29 | 31 ft |

## Maps from the surfaces

Drawn from the surfaces above, so they keep the surfaces' limits: inside the picks' hull only, no faults, each with
its error. In the scene each surface carries its structure contours; `GET /formations/map` draws three kinds, with
contours, the picks (used or set aside) and the property's outline, in the Formations tab and the 3D view:

- **Structure**: a unit's top against sea level, with its leave-one-out error. Contours by marching squares on the
  500 ft grid at a round interval giving about ten lines (or a stated one); a cell with a missing corner is skipped,
  so no line is drawn where there is no surface, and a saddle cell is read by its centre.
- **Thickness (isopach)**: the interval from a unit's top to a deeper unit's, upper less lower, where both are
  mapped; a gross interval between two sets of operators' filed tops, not net pay or a log-picked thickness. Where
  the surfaces cross the node is left empty and counted (one of them is wrong there). Its error is given only as an
  indication, the two surfaces' RMS errors taken as independent.
- **Coverage**: each node's distance to the nearest pick the surface rests on: where the surface is the wells' and
  where it is the interpolation's.

Around Section 70 the eight mapped units give seven intervals, none crossing anywhere: Dean to Wolfcamp from 51 to
458 ft (median 229, error about 87 ft), Lower Spraberry to Dean 700 to 1,031 ft, Wolfcamp to Strawn 1,228 to 1,694 ft.
A Wolfcamp node lies a median 1,694 ft from a pick, the farthest 7,117 ft. Inverse distance weighting draws circles
round single wells (bull's-eyes); they are the method's, shown as they are, and the error says how far to trust them.

## The landing bench

A horizontal's landing depth is read against the surfaces at the middle of its lateral: the deepest top above it
whose next deeper top lies below. Within the upper top's own error of it, the landing is said to lie near the
boundary (it may sit at the base of the unit above). More than 500 ft below the deepest mapped top, no bench is
read. A well whose two TVD records disagree by more than 300 ft gets no bench. Every reading is labelled an
inference from filed tops, never a log pick. The Wolfcamp's benches (A, B, C) are almost never filed separately, so
a Wolfcamp landing is said as the Wolfcamp with its depth below the filed top.

## Development corridors (`platform/subsurface/inventory.py`, the Inventory tab)

Brief section 16, as research: room in plan for parallel laterals in one landing unit inside the property's survey
polygon, at a spacing and an orientation a person states (or the unit's own existing figures, said so), kept a
stated buffer from the polygon's edge and a clearance from the unit's existing laterals and permits (a permit whose
landing unit is not read counts unless the person says not). Corridors are drawn dashed at the unit's interpolated
top; nothing chooses a landing depth or any drilling step.

The unit's existing spacing is each lateral's plan distance to its nearest neighbour in the same bench (within 15
degrees and 150 ft in depth), so stacked laterals do not read as close spacing. Section 70: the Wolfcamp's 30
laterals give 661 ft, and at that spacing the section has no Wolfcamp room left (0 corridors); the Strawn, with no
laterals of its own, at a stated 880 ft gives 2 corridors of about 5,320 ft at the unit's top, 10,240 to 10,456 ft
deep.

The report lists what the records cannot settle: reservoir quality, drainage, pressure depletion, parent and child
wells (the store's classes are counted), interference, geological continuity, ownership, lease rights (lease and
unit boundaries are not held), permitting (a field's rules or Statewide Rule 37 are not read) and economic
viability. A corridor is not evidence of reserves, drillable inventory, a right to drill or a permit.
