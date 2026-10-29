# Produced water in Texas: the regional context

Read 2026-10-29. This is a memo for whoever reads the oilfield rows (`oilfield-water.md`). **It is never a parcel
row**: no figure here is placed on a parcel, printed beside one, or used by any score, the Readiness Water score
included.

The rows give a parcel local facts, each with a date and a distance. This memo sets out the basin-wide figures they sit
inside: how much water comes up with Permian oil, where it goes, and why nobody can count it exactly. It covers the
four items new-sources §11 names. Each was read at its source where the source would answer, and each figure keeps
its scope (what is counted, where, which year). No two of these sources count the same thing.

## 1. No operator reports its produced water

- **The consortium:** "In the state of Texas, PW is not reported by the O&G operators" (Texas Produced Water
  Consortium 2024, §9.2, p. 74). Its volumes come from Enverus, a commercial dataset that estimates each well's water
  from the water-oil ratio in its annual well test.
- **GWPC:** "It was reported by the Railroad Commission of Texas (RRC) that they do not keep track of water volumes, nor
  do they require produced water to be reported, rather their produced water total is an approximation based on the
  reported injection statewide" (GWPC 2021, p. 24).
- **So every Texas figure is an estimate built from something else**: GWPC's from injection reports, the consortium's
  from well tests, and the AAPG paper's from "public and commercial databases".
- **Frac water is different.** Statewide Rule 29 makes the operator post each fracturing job on FracFocus with "the
  total volume of water used in the hydraulic fracturing treatment(s) of the well" (16 TAC §3.29(c)(2)(A)(viii)). What
  a job used is reported well by well. Where that water came from is not. That is why FracFocus is next-steps step 9.
- **The newsletter overstates the exemption.** Texas Tech's TAWC newsletter says frac water goes unreported "in part
  because state law exempts oil and gas producers from permitting requirements and from reporting requirements for
  groundwater use" (p. 3). District by district, that does not hold. Of the 49 groundwater districts whose rules were
  read by hand (`data/water/district_rules.yaml`):
  - 14 require a permit for a well that supplies frac water.
  - 2 require one only in some cases: Gonzales County and Panola County.
  - 1, Reeves County, exempts it by counting fracturing as part of an active rig's work.
  - The other 32 say nothing either way, which is not an exemption.

  The statute's exemption (Water Code §36.117(b)(2)) is for a well that supplies a rig actively drilling, and the
  districts read it differently (`oilfield-water.md`, item 4).

## 2. How much: the consortium's 2024 report

The consortium's report to the Legislature, *Beneficial Use of Produced Water in Texas* (October 2024), gives these
figures.

**Today's volume**
- "Currently, the daily water production from unconventional (horizontal wells) in the Permian basin is 12 MMBbls
  (1,547 Acre-Feet) split roughly 50/50 between the Midland and Delaware Basins" (p. 8).
- The study area is "the West Texas region", mapped as the two basins with "the intersecting Texas counties" (§9.1,
  p. 73). So the 12 million is horizontal-well water in Texas. It is not all produced water, and it is not New
  Mexico's.

**Forecasts**
- "The production forecast shows a maximum daily rate of 15 MMBbls (1,935 Acre-Feet) in 2042 in our projected base
  case" (p. 8). As arithmetic, 15 million bbl is 1,933 acre-feet; the report prints 1,935.
- The addendum's text gives "a maximum daily rate of 6.3 MMbopd and 19.4 MMbwpd in 2040" without naming its case
  (§9.5, p. 85).
- "TTU does not warrant the accuracy of the projected production of water or oil" (p. 84).

**Frac water**
- "In total, a maximum of 381,000 AFY would be required for hydraulic fracturing" (§9.5, p. 86). That is the
  forecast's peak, not current use.
- A survey of service companies covered about 59% of the Texas Permian's frac jobs (Table 6, p. 76). It found that
  produced water made up 66% of frac water in the Delaware and 62% in the Midland (mid-2024).
- The survey puts a job at about 21 million gallons in both basins. The report's FracFocus figures since 2022 are 21.1
  million in the Delaware and 22.4 million in the Midland.

**Water-oil ratio:** the 2014–2023 averages are 4.96 in the Delaware and 2.31 in the Midland (Table 9, p. 88).

**New Mexico's water, disposed of in Texas.** In Reeves, Loving and Culberson counties, reported disposal exceeds the
water their wells are calculated to produce. The consortium explains the gap as "an excess of SWD volume originating
from New Mexico estimated at 2.3 MMbwpd in 2023", rising to 3.9 million by 2034, citing B3 Insight (§9.2, p. 74).

**How the newsletter relays these figures.** Texas Tech's TAWC newsletter (Spring/Summer 2025, p. 3) carries an item
credited to Texas Pacific Water Resources.
- It gives the 12 and 15 million, but as the Permian "in Texas" generating produced water, without the report's
  horizontal-well qualifier.
- It then gives "8.1 million barrels per day (340 Mgal/d, 1,044 Ac-ft/d) current water use for oil and gas exploration
  and production in the Permian Basin in Texas".
- The report's text holds no current-use figure of that size. Its forecast peak for fracturing, 381,000 acre-feet a
  year, works out to 8.1 million barrels, 340 million gallons and 1,044 acre-feet a day: the newsletter's three numbers,
  to the digit. (The report's charts are images and were not read.)
- New-sources §11 took the newsletter's wording. This memo uses the report's: a forecast peak for frac water.
- The Texas Tribune and Inside Climate News (December 10, 2024) put the 12 million where the report does, on
  "unconventional, or fracked, wells in the Permian Basin".

## 3. Texas statewide: GWPC's 2021 volumes

GWPC's *U.S. Produced Water Volumes and Management Practices in 2021* is its fourth edition, dated November 2022 and
announced December 6, 2022.

- **Texas produced 8,107,645,550 bbl in 2021**, the most of any state and 31.4% of the U.S. total. The figure is
  "approximated from volumes reported for produced water management practices" (§5.27.1, p. 88).
- **How it was handled** (Table 5-54, p. 89):

  | Practice | Share |
  |---|---|
  | Injected for disposal by operators | 43.68% |
  | Injected for enhanced recovery | 32.14% |
  | Disposed of commercially or offsite | 24.18% |

  "The state did not report any beneficial reuse of produced water in 2021" (p. 88).
- **It fell from 2017, while oil and gas rose.** 2017 was 9,895,084,619 bbl, so 2021 was 1,787,439,069 bbl lower
  (−18.06%), while Texas oil rose 35.66% and gas 32.21% (Table 4-4, p. 24).
- **GWPC's reading of the fall:** water recycled into fracturing was never injected, so it was never counted. It cites
  the consortium's 2022 draft, which "mentions a 1,170,000,000 bbl volume that is being reused by the industry for
  hydraulic fracturing (HF) in the Permian Delaware and Permian Midland basins alone" (p. 24).
- **The report's prose and tables disagree.** The Texas section's prose gives +62% from 2012 to 2017 and −33.5% from
  2017 to 2021 (p. 88). Its tables' numbers give +33.1% and −18.1%, which this memo uses.

## 4. Delaware against Midland: the BEG paper

The paper is Smye, Yut, Reedy, Scanlon, Nicot and Hennings (Bureau of Economic Geology), "Challenges with managing
unconventional water production and disposal in the Permian Basin", *AAPG Bulletin* 108(12): 2215–2240 (December
2024). It is not open access, and AAPG's archive answered this session with 403. The abstract quoted here is the one the
publisher deposited with Crossref, read in full.

**What it found**
- "annual PW volumes from unconventional wells in the Permian Basin increased by a factor of 30 from 2010 to 2022."
- "Unconventional PW volumes in 2022 totaled approximately 5 billion bbl, with 70% from the Delaware Basin and 30% from
  the Midland Basin."
- The drivers are about 6,000 horizontal wells drilled in 2022, laterals of about 2 mi, and water-to-oil ratios
  "averaging 3.3 in 2022 and up to 10 locally".
- "almost all PW from unconventional production is managed by disposal into strata shallower (75%) or deeper (25%) than
  producing intervals."
- The harms it names: "induced seismicity linked mainly to deep disposal, drilling hazards related to overpressuring in
  shallow disposal zones, compromised integrity of older vertical wellbores, and surface discharges of PW."

**The Delaware–Midland finding.** Recycling into fracturing "would improve management in the Midland Basin, where PW
and hydraulic fracturing volumes are currently similar, but large excesses of PW (3.6 times hydraulic fracturing demand)
in the Delaware Basin will remain a challenge".

**Against the consortium.** The two disagree on the split:
- The paper puts 70% of 2022's unconventional water in the Delaware. The consortium splits today's 12 million "roughly
  50/50".
- The abstract does not say whether its Delaware includes the basin's New Mexico part. The consortium counts Texas
  counties only. They also use different years and datasets.
- Neither explains the other, so this memo sets them side by side and does not reconcile them.

They agree that the Delaware brings up more water for each barrel of oil. The consortium's water-oil ratio is 4.96
there against 2.31 in the Midland, and the Tribune gives "nearly five barrels of water ... for every one barrel of oil"
in the Delaware.

## 5. The figures side by side

The last column converts each figure to barrels a day by our own arithmetic, for scale only. **The figures count
different things in different places and years, and are not to be added or subtracted.**

| Figure | Source | What is counted | Where | When | A day |
|---|---|---|---|---|---|
| 12 million bbl a day | consortium 2024, p. 8 | water from horizontal wells | Texas part of the Delaware and Midland basins | "currently" (Enverus data to 2023–24) | 12 million |
| 15 million bbl a day | consortium 2024, p. 8 | the same | the same | 2042, base-case forecast | 15 million |
| 381,000 acre-ft a year | consortium 2024, p. 86 | water required for fracturing | the same | forecast peak | 8.1 million |
| 8,107,645,550 bbl | GWPC 2021, pp. 24, 88 | all produced water, approximated from injection | all of Texas, every basin | 2021 | about 22 million |
| about 5 billion bbl | Smye et al. 2024 | water from unconventional wells | Delaware and Midland basins (New Mexico in or out not stated) | 2022 | about 14 million |
| 1,170,000,000 bbl | consortium 2022 draft, via GWPC p. 24 | produced water reused for fracturing | Delaware and Midland basins | not stated in GWPC | — |

## 6. Where a parcel's rows meet these figures

| Regional finding | The row that carries the local fact |
|---|---|
| Disposal takes almost all of it, 75% into shallower strata | `disposal_wells`: the wells within 5 mi, their permitted and reported volumes and intervals |
| Induced seismicity, mainly from deep disposal | `seismicity`, `seismic_response_area`, `swd_screen` |
| Overpressure, and older vertical wellbores | `oil_gas_wellbores`, with each well's plugging and casing records, and `swd_screen` |
| Surface discharges of produced water | `produced_water_permits` (pending TPDES applications), `oilfield_water_quality` |
| New Mexico water disposed of in Reeves, Loving and Culberson | `disposal_wells` counts what the Texas wells reported, whatever its origin; it cannot tell New Mexico water apart |
| What produced water is like where it comes up | `produced_water_chemistry` |
| Frac water job by job | FracFocus, next-steps step 9, once the download is placed |

## What this memo is not

- **Not a parcel row.** No figure here reaches the map, the leads export, the portal or a score.
- **Not water anyone can have.** A basin's produced water is not a supply on offer. Under typical oil and gas grant
  language it goes with the mineral estate unless the surface owner expressly reserved it (*Cactus Water Services v.
  COG Operating*, Tex. 2025; new-sources §12). That question waits with the title tracer.
- **Not Acre's forecast.** Every projection here belongs to its source and carries that source's caveats.

## Sources (read 2026-10-29)

- Texas Produced Water Consortium, [*Beneficial Use of Produced Water in Texas*, report to the Texas Legislature,
  2024](https://www.depts.ttu.edu/research/tx-water-consortium/TXPWCFINALDRAFT.pdf), linked from
  [the consortium's 2024 report page](https://www.depts.ttu.edu/research/tx-water-consortium/2024-report.php). The PDF
  was created 2024-10-04, has 101 pages, and has sha256 `865c2f2e0cf1d672450b3ee0d6418e64c28caf9e08ad9be020e90a6d404c8755`.
- GWPC, [*U.S. Produced Water Volumes and Management Practices in
  2021*](https://www.gwpc.org/wp-content/uploads/2021/09/2021_Produced_Water_Volumes.pdf), November 2022: 119 pages,
  sha256 `04a8e6c1e03708cb2567053f1e1faf8d0b13ef55c040ca0f668e5e7be24797c7`. Also
  [GWPC's announcement of December 6, 2022](https://www.gwpc.org/us-produced-water-volumes-management-practices-in-2021/).
- Smye et al., [*AAPG Bulletin* 108(12), 2024, doi:10.1306/08082424025](https://doi.org/10.1306/08082424025). The
  abstract was read from [the publisher's Crossref record](https://api.crossref.org/works/10.1306/08082424025).
- [Texas Tech TAWC newsletter, Spring/Summer 2025](https://www.depts.ttu.edu/tawc/news/newsletter/SpringSummer25.pdf),
  p. 3.
- Martha Pskowski, Inside Climate News, with the Texas Tribune,
  [December 10, 2024, as republished by Click2Houston](https://www.click2houston.com/news/texas/2024/12/10/recycled-oilfield-water-could-aid-drought-stricken-west-texas/).
- [16 TAC §3.29, Statewide Rule 29, as Cornell LII publishes it](https://www.law.cornell.edu/regulations/texas/16-Tex-Admin-Code-SS-3-29).
