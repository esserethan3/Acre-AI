# Answer sheet — six questions, the short answer and where it comes from

For the presenter's hand at the 2026-09-24 workshop. Longer answers: `hard-questions.md`. Numbers:
`evidence-register.md`. Everything here is measured or quoted from a source record; nothing is a forecast.

## 1. How fresh is the data?

- **Parcels:** the appraisal rolls as loaded 2026-09-15 to 2026-09-22; 12,461,694 accounts in 253 of 254
  counties (the index's `latest` field per county; `/health` prints the totals).
- **Water and sewer CCNs:** the PUC's CCN files dated 2026-07-14, retrieved 2026-09-23.
- **Edwards Aquifer zones:** TCEQ's live regulatory map, retrieved 2026-09-23. **Groundwater districts:** TWDB's
  2019-11 polygons. **Major aquifers:** TWDB's delineation. **PGMAs:** TCEQ's 2009 map.
- **Every other line names its own source and date** on the page (flood map, wells, rainfall, rules …).
- **Standalone lead map** (`platform/app/`): each county's legend says "Built … UTC from …". A county refreshed
  before a layer changed shows the older date and is not re-labelled as current (`gap-register.md` B7).

## 2. How confident is the water read?

- Each water line carries one of three labels:
  - **VERIFIED FACT:** a public record with its source and date.
  - **ACRE ESTIMATE:** our own computation, labelled as ours.
  - **REQUIRES CONFIRMATION:** a question for the authority named beside it.
- **None of the three properties has a confirmed supply.** A CCN is a certificated service area, not a
  commitment to serve. A groundwater district, aquifer or Edwards zone at the centroid says which rules
  apply. It does not say that water is available or that a permit will issue.
- A nearby well is context, not an on-site measurement. A water level is a depth at one well on one day.
- The pages list what is still open: the district's permit, a yield estimate and a test well. The research
  panel shows 0 of N questions verified, because none has been asked yet.

## 3. Are the district and service-area boundaries right?

- **Method.** Every designation is read at the parcel's centroid: point membership only. It does not say
  that the whole parcel lies inside the area. A parcel that straddles a line is not flagged.
- **Correction on 2026-09-23.** We measured our stored layers against the agencies' own geometry at every
  indexed centroid (`precision_audit.py`). Simplification had moved parcels near an edge:

  | Layer | Parcels with a different reading | Counties | Distance from the source edge |
  |---|---:|---:|---|
  | Edwards zones | 2,174 | 13 | all within 60 m; 186 read two zones at once |
  | PGMAs | 829 | 38 | within 100 m |
  | Major aquifers | 22,621 | 179 | within 200 m; 5 small source polygons were missing |
  | Water CCNs | 7,560 | 192 | within 30 m; 12 service areas had vanished |
  | Sewer CCNs | 3,714 | 147 | within 30 m; 10 service areas had vanished |

  - All five layers were rebuilt at the source's own vertices (coordinates rounded to about 1 m).
  - A check on 1.34 million parcels in Comal, Kendall, Bexar, Hays and Travis leaves only differences
    within 1 m of an edge (16, 3, 40, 44 and 25 parcels).
  - All 253 counties with parcels were re-stamped from the rebuilt layers on 2026-09-23 (none failed)
    and the index rebuilt.
  - Afterwards each stamp was checked against the rebuilt layer at every indexed centroid. Still
    different: water CCN 1 parcel, sewer CCN 7, Edwards 0, PGMA 3, aquifers 1.
  - The 343,908 parcels that had never been evaluated for a CCN are all evaluated now.
  - Cities: 2,902 differ, 2,898 of them on Pearland's west edge in Brazoria. TxDOT's own Pearland
    polygon is invalid (it crosses itself), so which reading is right needs Pearland's city-limit map.
    Recorded, not changed.
  - We have no per-parcel before/after for the whole state: the before-snapshot was lost in a restart.
    Dallas, Collin and Bexar were measured before it: city status changed on 303 parcels, and 5,510
    were newly evaluated for a water CCN. Details in `gap-register.md` D11.
- **The three demonstration parcels** read the same in all six layers under the source geometry. Each
  centroid is at least 119 m from any edge.
- **Groundwater districts** (D1, closed): TWDB's polygons unsimplified. 35 of the 5,729 earlier
  contradictions remain unresolved boundary-sensitive results. The district's own map decides.
- The page keeps two states apart:
  - **"no groundwater district at the centroid"** (or "no certificated water provider (CCN)") means the
    point was checked and falls in no district or service area;
  - **"… not evaluated for this parcel"** means the pass never reached it. It is never shown as "none".

## 4. What is covered?

- **Parcels:** 253 of 254 counties. Donley's parcel geometry is not public by either route tried.
- **Water:** 111 datasets in a 254-county matrix. District datasets cover only the districts that publish
  them, and are never extrapolated to other counties.
- **Crop data (USDA Cropland Data Layer 2025, 30 m):** held for Comal and Kendall only.
  - Elsewhere the page says the CDL was not evaluated, not that there is no cropland.
  - With a drawn outline, the reading is a pixel mix plus the share of pixels that carry a class.
  - Without one, it is the class of the one pixel under the centroid.
- **Bexar:** 97 records stay quarantined from the lead exports.

## 5. What is the valuation evidence?

- **The assessed value is not a price.** The price card labels each value by kind (assessed, modeled,
  and, when entered, asking, sale and comparable) and names its source.
- **No closed-sales feed is licensed.** Texas is a non-disclosure state.
- **Asking prices read near the three properties** are not imported: the terms of use and a licence decision
  come first (`gap-register.md` C4).
- **The success-probability figure reads "not yet calibrated"**: it needs recorded diligence outcomes and
  has none.

## 6. Title and access?

- **Title:** not held. No deed reference is held for the three properties, and nothing here is a title
  search or opinion. The next step is the appraisal district's deed history and a title commitment (C1).
- **Access:** the road line is a straight-line distance from the centroid to the nearest mapped public road
  centreline. Frontage, physical access and legal access are all "needs confirmation" (C2). Example:
  Kendall 1-0576-0003-0020 is 2.0 mi from the nearest mapped public road, so an access easement is the
  question.
- **Acreage:** where the parcel layer and the roll disagree, both are shown and never averaged. Example:
  Kendall's parcel layer has 124.6 ac against the roll's 150.4 ac (C3).

## Demonstrated vs in progress

- **Demonstrated** (the live pages on the three parcels):
  - search → site brief → compare → comparison memo → acquisition memo → CSV/GeoJSON export;
  - the evidence labels;
  - the cropland line in Comal and Kendall.
- **Done since the rehearsal:**
  - the statewide re-stamp from the rebuilt layers (D11). The residual is 2,898 parcels on Pearland's west
    edge, waiting on Pearland's own city-limit map;
  - the statewide refresh of the standalone lead-map exports (B7). 253 of 253 counties with parcel data
    are current, and every file was read back with no count mismatch (01:11 UTC 2026-09-24).
- **In progress:** the outstanding records requests and letters, prepared but not sent (the Kinney letter
  included).
- **Not claimed:**
  - feasibility, a service commitment, available water, a permit, a price, legal access or title;
  - any comparison with a competitor.
