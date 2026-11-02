# A fair evaluation plan — ACRE AI beside the platform the group is already evaluating

Prepared 2026-09-23. The group is evaluating another platform. Nothing here claims anything about that
platform: nobody on our side has seen it, and this plan is written so that the same test can be run on both
without either vendor writing the questions.

## 1. Same properties, same criteria, same day

- **Properties.** The group brings the parcels — ideally three of its own live candidates plus the three
  in `runbook.md` (a strong one, a constrained one, one with an evidence gap). A parcel is identified by
  county and appraisal-district account number so both platforms are asked about the same tract.
- **Criteria.** One written acquisition target for the whole exercise: use, acreage band, water volume,
  power load, and any hard requirements (outside city limits, a certificated water provider, a floodplain
  ceiling). The target is written down before either platform is opened and does not change during the test.
- **Questions each platform must answer for each parcel, in writing:**
  1. Who serves water and sewer here, by certificate number, and what is the source and date of that answer?
  2. What share of the parcel floods (1% and floodway), by which map and which date?
  3. Which groundwater district permits wells here, what do its rules say about production, and what has the
     district itself published about levels, production and its desired future condition?
  4. What is the nearest measured water level and how far away is it — and does the platform say when there
     is none?
  5. What is the nearest transmission line and substation, from which dataset and date?
  6. What does the platform say it does NOT know about this parcel?
  7. Produce a printable brief and an export; do the numbers in them match the screen?
- **Scoring the answers.** For each question: *sourced* (a dataset name and an observation date are
  printed), *reproducible* (a second person gets the same answer), *honest about absence* (unknown is
  labelled unknown, not scored as "no hazard" or "no service"), *actionable* (the next step and the authority
  to ask are named). Four marks per question, per parcel, per platform. No weighting until the group agrees
  one.

## 2. The pilot

- **Scope.** Thirty days, one project the group is actually working, the group's own analysts using the
  portal on their own parcels. ACRE AI provides the portal, the runbook, and a weekly thirty-minute review.
- **Named decision owner (the group's side).** One person who signs the acceptance criteria before the pilot
  and the verdict at the end. To be named at the workshop.
- **Named owner (our side).** The integration owner for this release, who also fixes what the pilot finds.
- **Acceptance criteria (proposed; the group edits them before the pilot starts).**
  1. For every parcel the group screens, the brief prints a source and an observation date on each finding
     it scores; a finding without a source is a defect.
  2. Every "unknown" on a brief names the authority that can answer it.
  3. A parcel's score is identical on the site page, the compare table, the export and the memo generated on
     the same day.
  4. The three properties in the runbook reproduce their verdicts (LIKELY GO / LIKELY NO-GO / INVESTIGATE)
     on the group's own machine after the documented start procedure.
  5. Search returns within ten seconds warm; a site page within five seconds warm (first look at a parcel
     may take longer and says so).
  6. No fabricated figure: any number the group cannot trace to a store or a public record within the review
     is logged as a defect and fixed or removed.
- **What is measured during the pilot.** Parcels screened; briefs generated; findings the group's own
  diligence later contradicted (with the reason); unknowns that a district, utility or county later answered
  and how the platform recorded the answer; time from "new parcel" to "brief in hand".
- **Review date.** Thirty days after the pilot start, with the decision owner; a written verdict against the
  six criteria.

## 3. What is not in this plan

- No pricing, no return-on-investment figure and no cost comparison: none exists that could be sourced.
- No claim about the other platform's coverage, accuracy or security. If the group wants a head-to-head, it
  runs section 1 on both platforms itself and shares the sheet.
- No data purchase, no agreement with a data vendor and no request letter sent as part of the pilot. The
  64 prepared district letters stay unsent unless the group's decision owner asks for them to go out under the
  group's name and review.
