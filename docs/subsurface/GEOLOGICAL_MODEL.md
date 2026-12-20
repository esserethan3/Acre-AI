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

## The landing bench

A horizontal's landing depth is read against the surfaces at the middle of its lateral: the deepest top above it
whose next deeper top lies below. Within the upper top's own error of it, the landing is said to lie near the
boundary (it may sit at the base of the unit above). More than 500 ft below the deepest mapped top, no bench is
read. A well whose two TVD records disagree by more than 300 ft gets no bench. Every reading is labelled an
inference from filed tops, never a log pick. The Wolfcamp's benches (A, B, C) are almost never filed separately, so
a Wolfcamp landing is said as the Wolfcamp with its depth below the filed top.
