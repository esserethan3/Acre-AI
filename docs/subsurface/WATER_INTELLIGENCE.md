# Water intelligence

## Completion water (`platform/subsurface/water.py`)

**Reported.** A FracFocus disclosure's base water (US gallons) over its well's gross perforated interval: gallons and
barrels per perforated foot, for every completed horizontal in the scene with both. Shown as reported.

**Estimated.** A planned completion's water: the comparables' intensity (low = 10th percentile, median, high = 90th)
times a lateral length the user states, or, for a permit with no completion, the lateral its constructed path
implies. In gallons, barrels, acre-feet and cubic metres, and as a rate over a stated number of days.

Never said: that a permit will be drilled or when; that the water is fresh (a job may be supplied with produced or
recycled water, which the disclosures do not separate reliably); that any supply is available.

Around Section 70 the comparables are the scene's completed horizontals with a disclosure; the Water view lists
them by completion year.

## Groundwater in 3D

The drillers' reports (TWDB SDR) within the scene: each water well drawn from the ground to its borehole depth, its
screened intervals as thicker segments, its reported water levels as markers, with its test yields in the hover
and the Water view. A driller's report gives depths below land surface and no elevation, so each is drawn from the
scene's ground level, said so. Nothing here infers sustainable supply, a water right, contamination or any
connection between a water well and an oil or gas well from proximity.

## Water-supply scenarios (`POST /economics/water`)

Preliminary revenue and costs for a source serving the area's completions, in three cases: the demand's low, median
and high. The demand is the permits here with no completion on file at the comparables' intensity, a stated lateral
and well count, or a figure the person states. The volume served is the demand times a stated share, no more than
the source's stated deliverable rate over the delivery window; that rate is never assumed, and where it is not stated
the result says the volume is checked against no supply. Energy is the lift over the pump's efficiency at a stated
power cost; the lift is stated, or the drillers' reports' median latest level plus their median test drawdown, said
as a reference and not any source's pumping level (with no drawdown reported, said to be too low). Transfer,
trucking, pipeline, storage and operating expense are stated or labelled examples. The answer: gross revenue, net
cash flow (undiscounted), the break-even price a barrel and the break-even volume. Never a contract, a quote, a
supply commitment, or evidence that the water exists, may lawfully be produced, or would be bought.

## Not yet built

Aquifer tops and bases as surfaces; groundwater district boundaries in 3D (the integration's Water tab reads them
in plan); surface casing against the deepest water well (the casing strings are in each well's record); supply
property search near planned activity (the integration's water search answers in plan); opportunity alerts.
