# The geometry engine

## Minimum curvature (`platform/subsurface/mincurve.py`)

Stations (measured depth, inclination, azimuth) are joined by the circular arc tangent to both directions (SPE
84246). For unit tangents t1 and t2, dogleg b = angle(t1, t2), ratio factor RF = (2/b) tan(b/2), step =
(dMD/2) RF (t1 + t2), severity = b / dMD in degrees per 100 ft.

Handled: degrees in, radians inside; feet throughout; a dogleg below 1e-4 rad by the series
1 + b^2/12 + b^4/120 + 17 b^6/20160; the dogleg from the tangents with atan2, so 359 to 1 degrees is 2 degrees;
true, grid (plus convergence) and magnetic (plus declination) north, refused without the correction; a survey that
starts below its tie-in joined by the arc from the tie-in's direction, and said; repeated stations dropped once;
a depth that goes back, a conflicting repeat, an angle out of range or a missing number stops the computation; a
gap over 1,000 ft is kept and said; a severity over 60 degrees per 100 ft is flagged as a likely misread.

Derived by stated rules: kickoff (the last station before the inclination passes 3 degrees), landing or heel (the
first at 80 degrees or more), toe (the last of a landed hole), lateral length along the hole and in plan, closure,
vertical section on any azimuth, TVD below sea level and elevation from the depth reference's elevation.
`at_md` places a depth between stations on the arc (by slerp of the tangent), not on the chord.

Validation (the suite): exact cases (vertical; constant inclination; a 10 degree per 100 ft build from vertical to
horizontal reproduces KOP + R and R exactly; a point between stations on that arc); the wraparound turn; the series
at a vanishing dogleg; three fixed surveys against wellpathpy 0.5.0's minimum curvature to a millionth of a foot; and,
outside the suite, 300 random surveys (up to 60 stations, inclinations to 179 degrees, turns across north) agreeing
with wellpathpy to 3e-12 ft.

## Paths from records (`platform/subsurface/trajectory.py`)

No survey stations are held, so a drilled well's path is a stated construction (class B):

- **Horizontal:** straight down to a kickoff, one build curve to 90 degrees at the landing TVD, a straight lateral at
  that depth to the recorded bottom-hole spot. The curve's radius is solved from the first perforation's measured
  depth and the TVD, R = (MD - TVD) / (pi/2 - 1), when that gives 200 to 2,000 ft; else 10 degrees per 100 ft. The
  landing TVD is FracFocus's, else the Full Wellbore file's total depth; a TVD deeper than the first perforation's
  measured depth is impossible and set aside. Two TVD records more than 300 ft apart make the depth, and the bench,
  uncertain, and say so.
- **Vertical:** straight down to total depth (a vertical hole drifts; its inclination report is not held).
- **Deviated:** a straight line from surface location to bottom-hole spot at total depth.
- **Planned (D):** a permit with no completion, drawn from its locations at its permitted depth.
- **Limited (C):** locations only; nothing is drawn under ground.

Each construction is checked against the records it did not use: its measured depth at the bottom-hole spot against
the deepest casing shoe; its lateral against the perforated length. On Section 70's eleven horizontals the first
differs by -298 to +221 ft (1 to 1.5 per cent of 19,000 to 20,600 ft) and the second by -231 to +325 ft.

Depths are placed against sea level from the filing's elevation point. An elevation more than 300 ft from the
area's median filed elevation is taken as a filing error (one in Section 70's area files 247 ft KB in country at
2,700 ft) and the area's level is used, said on the well.

## Class A from an uploaded survey (`platform/subsurface/surveys.py`)

A survey's text is read from its header (measured depth, inclination, azimuth; its own TVD, north and east where it
has them); rows that are not all numbers are left out and counted, and nothing is guessed. Azimuths are turned to
true north: magnetic by the stated declination, grid by the convergence of the projected system the uploader states
the survey used, at the well (pyproj; on EPSG:32139, NAD83 Texas Central, it is 0.80 degrees at Section 70). The
path is computed by minimum curvature from the well's surface location and its depth reference (the stated one, else
the filed elevation), then turned onto the scene's frame by the frame's convergence at the well, and recomputed in
whatever frame a scene uses. It is checked against the records it did not come from: the bottom-hole spot (250 ft in
plan), the vertical depth on file (150 ft at the landing), the perforations' measured depths, the record-built
path's largest distance from it, and the survey's own columns (5 ft). An administrator other than the uploader
accepts it; the well is then class A in that workspace, with its perforations placed on the survey by measured depth
and no part of its path estimated.

## Cross-sections (`platform/subsurface/xsection.py`)

A section runs from A to B on the ground. Each point of a path is taken to its distance along the line and its
distance off it, positive to the right looking from A to B. Each segment between two points is clipped to the
corridor (along from 0 to the line's length, off within half the corridor) by the Liang-Barsky method in those two
coordinates, its elevation carried linearly along the segment, so a lateral crossing the corridor is drawn only
where it lies inside it, and a vertical segment is kept whole or not at all. The drawn points keep their distance
off the plane: the drawing labels each well with the farthest of them, so a projected position is never read as one
on the line. The interpolated tops are sampled along the line every 50 ft or one three-hundredth of its length,
whichever is longer, from the formation surfaces' grids (bilinear), left blank outside a grid or its picks' hull.
The line's stretches in each tract of the survey drawing and in the property come from their polygons' intersection
with it (shapely). A worked case on a small scene is held in the suite, the numbers checked by hand.
