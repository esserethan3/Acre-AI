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

## Injection and disposal wells (`platform/subsurface/uic.py`)

The Commission's UIC records round the property (`GET /uic`): each well's UIC and API numbers, its type (disposal
into a nonproductive or a productive zone, secondary recovery, storage), its permit's dates, the permitted
interval, rate and pressure, and what its H-10 reports carried in the store's twelve-month window. The Layers
panel draws each permitted interval below the scene's ground (orange disposal, green recovery), and the unit its
top and bottom lie in is read against the interpolated formation tops, an inference. Round Section 70: four wells,
two disposing into the San Andres, one below the deepest mapped top, one recovery injector across the Spraberry
and Wolfcamp. A permit is not an injection: a permitted rate is not a volume injected, and a reported volume
against a permitted one is a ratio, never spare capacity. The injection well's own ground is not held, so its
interval hangs from the scene's ground, said so. Nearness proves nothing about connection, integrity or
contamination. The screener takes a distance from a disposal well.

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

## Opportunity alerts (`platform/subsurface/alerts.py`)

A person saves a supply location to watch, stating everything about it: where it is, a label, what it can deliver
(barrels a day, the owner's own figure), the farthest it would move water, the counties it serves and operator numbers
to watch (if any), the least demand worth a look, and the date from which permits count as new (a year before the
records were taken, unless stated). Read from the wells store each time the alert is looked at:

- the horizontal permits with no completion on file within the distance, issued since the date, each with the planned
  lateral its locations and permitted depth imply (the same construction as the 3D scene's planned wells);
- the completion water a lateral foot that the completed horizontals within the distance disclose (10th, 50th and
  90th percentiles), and so the demand range the permits would carry;
- the alert's sentences (how many permits, their combined planned lateral, the demand range, and that freshwater
  requirements and timing remain unverified); it is due when a permit not yet acknowledged matches and the median
  demand reaches the stated least demand;
- a research priority from 0 to 100: a weighted sum of factors between nought and one (new permits against eight,
  their lateral against 80,000 ft, nearness, median demand against a year of the stated supply, how many completions
  the intensity rests on, the share issued in the records' last 180 days, the share with a lateral worked out), every
  weight stated. Existing infrastructure and regulatory considerations are listed as not scored, never given a
  value. It is a priority for where to look first, not a valuation, a likelihood or a forecast.

The held permit record carries no operator number, so an operator filter is said not to apply. A person marks the
permits seen (only later ones are new), adds notes (research tasks, calls made) and keeps a follow-up status
(watching, researching, in discussion, closed). Nothing is sent. Around Section 70, within six miles since
2025-11-08: 25 permits, 327,744 ft of planned lateral, 12.9 to 18.5 million barrels at the 565 nearby completions'
intensity.

A sweep (`POST /sweep`, or `notices.py` for a scheduler) keeps a notice of the permits near each saved supply that
were neither acknowledged nor noticed before, once each; nothing is sent by default.

## Not yet built

Aquifer tops and bases as surfaces; groundwater district boundaries in 3D (the integration's Water tab reads them
in plan); surface casing against the deepest water well (the casing strings are in each well's record); supply
property search near planned activity (the integration's water search answers in plan); infrastructure and
district rules in the alerts' priority.
