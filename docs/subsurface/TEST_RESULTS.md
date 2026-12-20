# Test results

Recorded 2026-12-20 (UTC) on branch `feature/renovo-subsurface`. Every figure here is from a run on this machine.

## The suite (`platform/subsurface/test_subsurface.py`)

78 of 78 checks passed: minimum curvature (exact vertical, straight and circular-arc cases; a point between
stations on the arc; the 359-to-1 turn; the small-dogleg series; three surveys against wellpathpy 0.5.0 to a
millionth of a foot; magnetic and grid references; every refusal; derived points; no step longer than its course),
units, well ids, the record constructions (solved curve, impossible TVD set aside, elevation filing error set aside,
planned, limited, vertical), the crosswalk and surfaces (a wild pick set aside, cross-validation, benches near and
far below a boundary), measurements (parallel, skew, points, separation, footage, spacing), the screener's sentence
reading, the water estimates, a real Martin County scene (no operator or lease name in the scene, the report or the
exports; the 13.1-acre difference derived; the open questions), and the API (health, 404, 422s, water demand, the
parse route, a plan without the module refused).

## Independent cross-check, outside the suite

300 random surveys (3 to 60 stations, inclinations up to 179 degrees, azimuth turns across north) computed by this
engine and by wellpathpy 0.5.0's minimum curvature: the largest difference in TVD, northing or easting at any station
was 2.7e-12 ft. (wellpathpy was installed in a scratch environment, not as a dependency.)

## Types

`pyright platform/subsurface`: 0 errors, 0 warnings.

## The browser (`platform/subsurface/browser_check.js`)

32 of 32 checks passed against a portal on a throwaway database with `ACRE_SUBSURFACE=on`, headless Chromium with
software WebGL (SwiftShader), every host but the portal blocked: the scene with 112 real wells, none drawn as
surveyed; selection and the inspector; operator and lease names absent; production with its basis; the documents and
why the completion records are not read; landing colours said as inference; the section along a lateral; the
timeline at 2015; well-to-well separation as indicative; the six table views; a story step; the six report and
export formats; a sentence read into filters; the PNG export; a 400-pixel phone width with no sideways scroll; no
page errors.

Performance on that software renderer (no GPU in this environment): the scene ready in 0.6 to 3.2 s (cached and cold),
9 to 13 frames a second while idle-rendering. A machine with a GPU renders the same scene at display rate; this was
not measured here. The scene answer is about 1.3 MB of JSON, built in about 1.8 to 2.6 s, cached 15 minutes.

## Not run

The repository's whole gate (`platform/checks.sh`) on this branch: see PROGRESS.md for its run.
