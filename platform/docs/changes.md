# Historical Change Detection — what the photographs show happened

The aerial shows one day. The NAIP archive holds the same window every two
or three years back to about 2010 — USDA's orthophotos in four bands (red,
green, blue, near-infrared), public domain, via the Microsoft Planetary
Computer — so the question every buyer asks on the ground, "what has
happened here since?", can be asked of the photographs: what was cleared,
what was built or paved, where a pond was dug or drained, what grew back,
on the tract and around it.

`platform/portal/changes.py`. Two years read on one grid, compared with
the controls the method needs, and reported with them.

## The comparison

1. **The years.** One STAC search on the window (the aerial's window: 2.4
   circle diameters of the parcel's area, 300 m to 4 km) lists every NAIP
   year with a scene touching it. The default pair is the latest year and
   the earliest within a decade of it; the site page lets a user pick any
   two. A year whose scenes carry only three bands is skipped — no
   near-infrared, no vegetation index.
2. **One grid.** The earlier year is read into a 768-pixel window and the
   later year onto the same bounds in the same projection (a window of a
   few kilometres crosses quarter-quad edges, so each year is composited
   from the scenes that touch it, the one under the centroid first). At a
   200-acre tract that is about 3.4 m a pixel; a 15 m house is four pixels
   across.
3. **Co-registration.** NAIP orthophotos are specified to a few metres, and
   two years can disagree by that much — enough to paint every edge as
   change. The later window is laid on the earlier by phase correlation of
   the grey images; a shift within twelve pixels is applied (the rolled-in
   edge blanked) and stated in metres; a larger one is not trusted and not
   applied.
4. **Radiometric normalisation.** Two cameras a decade apart do not agree
   on brightness. The pixels whose vegetation index (a ratio, and so
   gain-blind) moved less than 0.05 are taken as pseudo-invariant; each
   band of the later year is fitted to the earlier over them by a linear
   gain and offset, refitted without the residual outliers, and left alone
   when the fit falls outside 0.5–2.0. The fits are reported.
5. **The indices.** NDVI (near-infrared against red), NDWI (green against
   near-infrared) and brightness, each smoothed 3 × 3; the differences
   later − earlier.
6. **The threshold.** The robust spread of the NDVI difference over the
   valid ground (1.4826 × the median absolute deviation) times k = 2, with
   a floor of 0.10 — two NAIP years disagree by about that on unchanged
   ground. The same for NDWI.
7. **The classes.** A pixel that lost vegetation (the difference below
   −threshold, and vegetated before) is *cleared or graded*, or *new hard
   surface* when the later ground is bright (above the window's 75th
   percentile) and unvegetated — a roof, paving, caliche or bare earth; a
   pixel whose water index rose past the threshold to above 0.15 with the
   near-infrared dark (water absorbs it; a white roof does not) is *new
   water*; the reverse is *water gone*; a pixel that gained vegetation is
   *greened*. Water is classed before clearing — a new pond lost its
   vegetation too. A one-pixel opening strips the slivers that a residual
   shift leaves along edges.
8. **The patches.** Connected pixels of one class; those under a tenth of
   an acre are dropped (a shadow, a vehicle, a tree). Each patch carries its
   acres, its share inside the parcel's outline (on the tract at half or
   more), its centre in lon/lat, and its elongation — four times longer
   than wide is *linear*: a road, a drive, a pipeline or a line's corridor
   reads this way.
9. **The sensitivity.** The classes are re-run at k − 0.5 and k + 0.5 and
   the on-tract acres at each are stated beside the count. A count that
   triples at the lower k, or a class that appears or vanishes, is a
   *fragile* detection and the facts say "read the photographs, not the
   count".
10. **The season.** The two dates' months are compared; more than two
    months apart in the calendar is a season mismatch, and the facts say a
    vegetation difference may be phenology, not the ground. A wet year
    against a dry one reads the same way, and the notes say so.

## What comes out

- **The image.** Three panels — the earlier year, the later year, the
  later year with the classes painted (orange cleared, red new hard
  surface, blue new water, purple water gone, green greened) and the
  parcel's outline in cyan — with a legend and a scale bar, cached per
  parcel under `ACRE_CHANGES` (default `cad_local/changes`, never in git)
  with its meta.
- **The facts.** "change on the tract since NAIP 2012-06-25 → 2022-06-10:
  new hard surface 4.9, cleared or graded 10.1 — 15.0 acres in 33 patches";
  what is around the tract within the window; the linear patches; the
  bright patches with the reminder that the roll's improvement value and
  the aerial say what they are; the season line when it applies; the
  sensitivity line; the shift applied.
- **The site page.** Under the aerial, "What changed": the image with its
  alt text, the facts, the patches on the tract (kind, acres, linear), a
  year picker that runs the comparison on any pair the archive holds, and
  the legend with what each class means. A pair that somebody picks is
  kept beside the parcel's own, which every other page and memo goes on
  showing.
- **The Site Readiness Engine.** The development read states the change
  on the tract as a fact — with "a fragile count" or "seasons apart" where
  they apply — and, where a bright patch appeared, asks what it is. No
  points move: a photograph is a question for the visit, not a score.
- **The memo.** Section 1, after the aerial and the outline: the three
  panels, the facts and the patches on the tract.
- **The API.** `GET /api/site/{county}/{apn}/changes.json` — the summary
  (without the scene ids), the facts, the alt text, the image URL and the
  legend; `from_year` and `to_year` pick a pair (four-digit years, the
  first before the second; a pair the archive does not hold falls back to
  the default); `fetch=0` reads the cache only. `GET …/changes.png` serves
  the parcel's own image, and with `?v=2016-2022` the one of that pair.
  The first look takes ten to twenty seconds — two windows read by byte
  range from the blob store — and the second is free.

## Bastrop R71307, 2012 → 2022

Both photographs flown in June, 3.4 m a pixel, a 6.9 m shift applied.
15.0 acres of change on the tract in 33 patches — 4.9 of new hard surface,
10.1 cleared or graded — and 55.5 around it; but at k = 1.5 the on-tract
count is 64 acres and at k = 2.5 it is 2.7, so the facts call it fragile:
June 2012 followed the 2011 drought and June 2022 was dry, and the thinning
the classes paint across the wooded ground is as likely a dry year as a
dozer. The photographs, side by side, settle it in a glance — which is why
they are the deliverable and the count is the caption.

## What it is not

A permit search, a survey or a site visit. The classes are index
differences at typical thresholds on two days' photographs: a shadow, a
haze, a wet spring, a drought, a mowed field and a burned one all read as
change; a roof and bare caliche read the same; a structure under trees
does not read at all. The roll's improvement value, the Overture
footprints, the aerial and a visit say what a patch is. The two years are
what the archive holds — every two to three years, and 2022 the newest on
the host for most of Texas.

Tests: `platform/etl/test_etl.py` ("change detection") builds a synthetic
pair — a field with a cleared patch, a white roof, a new pond, a drained
pond, a road strip and thinned brush, then a gain, an offset and a shift —
and checks the shift found, the gain fitted, each class, the precedence of
water over clearing, the minimum mapping unit, the linear call, the
on-tract placement, the sensitivity, the facts, the overlay and the image;
`platform/portal/test_portal.py` runs the routes on stubbed scenes and
windows and checks the payload, the development read and the memo.
