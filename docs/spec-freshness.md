# Spec freshness — how facts expire, and how to see it coming

The engine's two standing rules are *re-verify on TTL* and *unknown lowers
confidence*. Both are enforced by a very small amount of code, which means both
can be switched off by a very small mistake. This is how to check they are on.

```bash
python3 landspec.py          # spec health, expiring facts, live feed coverage
python3 landfeeds.py         # poll the district feeds (add --write to save)
python3 landfeeds.py --only eaa_cpm_v1 --write   # poll one feed; the rest stay
python3 landfeeds.py --again # ask again the sources that refused
python3 landbacktest.py      # 30 checks, 9 of them freshness
```

## The audit

`python3 landspec.py` prints three things that matter here.

**`as of <date>`** — the date every fact is aged against. It is the real date
unless `ACRE_TODAY` is set. If this ever shows a fixed date you did not ask for,
nothing in the ruleset can expire.

**`EXPIRING WITHIN 14 DAYS`** — BLOCKING facts approaching their TTL. A BLOCKING
fact that lapses takes its county out of scoring on the day it does, so this
window is the time you have to re-verify it against the primary source. Reading
about it after the fact is too late; that is why the audit reports forward as
well as backward.

**`LIVE FEED COVERAGE`** — every `parser_id` declared in `county_rules.yaml`
against the readings actually in `feed_state.json`:

| | |
|---|---|
| `live` | polled and parsed; the fact refreshes on its own |
| `BLOCKED` | tried and failed — the note says why |
| `MISSING` | no record at all; should not happen now that failures are written |

A `BLOCKED` district scores on its **last hand-entered value**, which cannot age
out on its own and will not correct itself. That is not a reason to panic — a
verified value is still a verified value — but it is a thing to know.

## Why failures are written down

`write_state` used to persist only readings where `ok` was true. `poll_spec`
built a perfectly good failure record — `fetch blocked (HTTP 202, 190 bytes
(challenge/stub?)) — keeping verified spec value` — and it was constructed and
then dropped on write. A district behind a bot challenge simply vanished from the
file, which is indistinguishable from one that was never configured.

That is how `htgcd_drought_v1` went unnoticed. Hays Trinity GCD answers automated
requests with a challenge stub, so its moratorium fact — the one disqualifying
all 115,534 Hays parcels — sat frozen at a hand-entered value while looking, from
the spec, exactly like a live feed.

Failures are now stored. `apply_overlay` independently skips anything without
`ok: true`, so a stored failure can never reach a score; it is a record that the
source was tried and did not answer, which is a different statement from silence.

## A blocked poll must not delete the last good reading

Storing failures fixed one half. The other half: `write_state` replaced the
whole readings map, so a failure *overwrote* the last success. Cow Creek GCD
answered "Drought Stage 2" one morning and returned 403 that afternoon; the
good reading vanished and Kendall silently fell back to a hand-entered spec
value with no record that a real reading had existed hours earlier.

A stage read three days ago is still a stage read three days ago. So a failed
poll now **carries the prior good reading forward at its ORIGINAL `as_of`** —
never restamped, or it would be immortal — with `last_poll_failed` and a
`[NOT REFRESHED — reading still as of …]` note. It ages out on its own through
`apply_overlay`'s freshness window instead of disappearing. A parser with no
prior success keeps its failure exactly as before.

`load_state` was also made total. It caught only `FileNotFoundError`, so a
truncated or zero-byte `feed_state.json` raised `JSONDecodeError` out of every
caller. Scoring must degrade to "no live readings" — a state the module already
handles — rather than stop because a cache file is malformed.

## The declaration date is not the fetch date

Every parser stamped its reading with the day it ran. Hill Country UWCD's notice
is live on its site today and was declared at the **August 8, 2023** board
meeting. A stage stays in force until it is changed, so the notice is still the
district's current position — but three years without a revisit is a reason for
doubt, and that doubt has to live somewhere other than a human's memory.

Readings now carry `declared_on` alongside `as_of`, and `age_confidence()`
applies **one** threshold at 730 days. Deliberately one, and deliberately that
far out: a drought stage is not news that goes stale in a week, and penalising
BSEACD's actively-maintained page for holding a stage a year would have been
noise dressed as rigour. A reading with no published declaration date is not
penalised at all — absence of a date is not evidence of age.

## Recommended is not ordered

Hill Country UWCD *"recommends a 20% reduction in daily water demands"* and
*"encourages all permit holders to comply"*. The EAA's critical-period reduction
is enforceable against a permit. The water sub-score priced both at
`pct × 0.25` and labelled both "curtailment up to N%" — the map asserting a
restriction nobody imposed. Parsers key a recommendation under `voluntary_*`;
it now carries half the weight and says which it is.

## The poll asks the way the crawlers ask (2026-11-15)

`landfeeds.py` fetched the district pages without a look at robots.txt, and each
poll asked again the sites that had refused the one before it: Cow Creek's 403
and Hays Trinity's challenge of 2026-08-27 would have been asked again at the
next run. It keeps the rule the repository's crawlers keep now
(`platform/bulk/robotsrule.py`):

- **robots.txt first**, once a poll and before any page of the site. A page it
  disallows, or a redirect to one, is not requested, and its Crawl-delay is
  kept. What each site's file said is kept in `feed_state.json` under `robots`.
- **A refusal is the site's word.** A page answered 401, 403, 406 or 407, a
  robots.txt refused, or the 202 of a bot challenge is recorded as `refused`
  (the day, and what the site answered). It is never retried, and later polls do
  not ask that source until a person passes `--again`. A refusal keeps the last
  good reading at its own date, as every failed poll does.
- **A poll of some feeds** (`--only eaa_cpm_v1,bseacd_drought_v1`) leaves the
  other feeds' records as they were. `write_state` replaced the whole map
  before, so a poll of one feed would have dropped the rest.

The two refusals the file already held, Cow Creek's and Hays Trinity's of
2026-08-27, are written as `refused`. Cow Creek's site answered the
permit-register crawler on 2026-09-22; a person who wants its stage polled again
passes `--again`.

**Blanco-Pedernales' parser reads the page as it is now.** Its `/drought` page
no longer carries the dated Drought Update line; it lists the stage's press
release and handout ("Press Release Drought Stage 3 (Severe)", "DROUGHT STAGE
3-Handout 20260504"), read where every one names the same stage. Two older
faults go with it. The release's date was stamped as the reading's `as_of`, so a
release more than 14 days old never reached a score, and Blanco's stage had not
since April: it is the declaration's date now (`declared_on`), aged by
`age_confidence` as every parser's is. And the goal was the table's first cell,
Stage 1's 5-10%, whatever the stage: it is the stage's own cell now, a range
read at its floor.

**The DSL-2 suite no longer depends on the day of the last poll.** It scores
through the live overlay, and its drought check needed Burnet's stage unpolled,
which held only because `feed_state.json` had not been written since 2026-08-27:
a poll would have failed it for the 14 days a reading counts. The check makes
the unpolled stage from the file alone now, and a second check applies a fresh
reading to a copy and finds it scored as read.

## A reading past its TTL in the water score (2026-11-15)

`run_gates` says it does not know when a moratorium reading is past its TTL,
and `score_water` read the same reading as current: Hays Trinity GCD's
emergency stage, moratorium and 40% curtailment, and the EAA's Stage 3 under
Medina, all read on 2026-07-21, were scored in November as though read that
day. The water score now scores such a reading both ways, as last read and as
never read, and takes the lower score at the lower confidence. Losing sight of
a district never raises a parcel's score, and a restriction last seen there
still binds; a reading that restricted nothing is scored as never read. The
lines say when the reading was last made, and the record's unknowns name it.
The engine suite holds it in five checks.

Measured on a 40-acre well parcel in every county: on the spec alone only Hays
and Medina move, and neither one's score. Hays' water confidence falls from
0.63 to 0.45 and Medina's from 0.725 to 0.45, which widens each parcel's band by
1.4 and 2.2 points a side; the water sub-scores (0 and 40) and the scores (42.8
and 51.0) stay. Through the overlay of 2026-11-15 only Hays' lines move:
Medina's EAA reading is the poll's.

**The overlay's TTL is its window.** It wrote each reading it applies with a
TTL of 7 days and applies a reading for 14, so from a reading's eighth day the
moratorium gate said it did not know on a reading the overlay still applied,
and from its fifteenth passed on silence. With the poll of 2026-11-15 made nine
days old, the gate said so for a well parcel in each of the eight polled
counties; it passes in each now but Hays, where Hays Trinity's own reading of
July is past its TTL. A reading the overlay applies carries the 14 days it is
applied for.

## Current state

Ten of eighteen feeds are live: `bseacd_drought_v1`, `eaa_cpm_v1`,
`ctgcd_drought_v1`, `bpgcd_drought_v1`, `hcuwcd_drought_v1`, and since
2026-11-15 `hgcd_drought_v1`, `recrd_drought_v1`, `eaa_uvalde_v1`,
`tgrgcd_drought_v1` and `cuwcd_drought_v1` (below). Of the rest:

- **Three districts had MOVED, and the spec recorded dead domains.** An earlier
  note said `comaltrinitygcd.org`, `guadalupecountygcd.org` and
  `hillcountryuwcd.org` "do not answer at all". All three are **NXDOMAIN** —
  confirmed against a public resolver, not just this egress — and all three
  districts have live sites elsewhere. *"Unreachable"* and *"that host does not
  exist"* are different findings, and only the second one tells you to go
  looking for the real address. Corrected to `hcuwcd.org`,
  `comaltrinitygcd.com`, `gcgcd.org`.
- **`hcuwcd_drought_v1` (Gillespie) is now live** off that correction, and it
  matters: Gillespie's water sub-score was the unpolled default of **50.0**, and
  the district is actually in **Stage 4 Drought — Critical**. It scores **27.5**
  now. 240 Gillespie leads were being scored on a neutral default while their
  district sat in critical drought.
- **`comaltrinity_v1` and `guadalupe_gcd_v1` stay unregistered on purpose.**
  Both sites answer; neither publishes a stage. Comal Trinity's drought page is
  explanatory text that links out to the US Drought Monitor for FIPS 48091 — a
  *meteorological* classification is not a *district* drought stage, and
  substituting one for the other is the same error as reading the Edwards
  recharge zone for the aquifer. A parser that read "no stage found" as "no
  restriction" would be a lie.
- **`swtcgcd`, `bcragd`, `medina_gcd`** resolve but reset the connection
  (`swtcgcd.org` → `swtcgcd.com` and `medinagwcd.org` → `mcgcd.org` are both
  moves). Medina County GCD's site at `mcgcd.org` answered on 2026-11-15 and
  states no stage, so `medina_gcd_v1` stays unregistered, as Comal Trinity's
  and Guadalupe County's do; Medina's record points the feed there from that
  day.
  **`evergreen_v1`** serves static HTML that publishes no stage at all.
  **`cowcreek_drought_v1`** began returning 403 on 2026-08-27 after answering
  earlier the same day.
- **`htgcd_drought_v1` (Hays Trinity)** — still blocked by a bot challenge.
  Defeating it is out of bounds; the cure is an official endpoint, an ordinary
  browser poll from the operator's machine, or dated manual entry. Its staleness
  no longer excludes the county — see the starved-gate handling in
  [platform/docs/value-leads.md](../platform/docs/value-leads.md).

**The poll of 2026-11-15** asked four feeds, under the rule above, and Blanco's
again once its parser read the page:

- `bseacd_drought_v1` (Travis, Hays): Stage 3 Exceptional Drought, effective
  2025-10-01.
- `eaa_cpm_v1` (Hays, Medina, Atascosa, Comal, Guadalupe): Stage 2 CPM for the
  San Antonio pool, a 30% reduction; J-17's 10-day average 645.2 ft.
- `ctgcd_drought_v1` (Burnet): Stage 2 (Moderate), from an undated announcement
  (confidence 0.7).
- `bpgcd_drought_v1` (Blanco): Stage 3 (Severe Drought), from the district's
  press release and its handout of 2026-05-04 (confidence 0.7); the stage's goal
  a 20-50% reduction in groundwater use, read as 20.

Hill Country UWCD was not asked: its site answered the permit-register crawler
406 on 2026-09-22 (`data/water/district_permit_registers.json`). The four
readings count through 2026-11-29, 14 days, and every scoring path is back on
the raw spec after that until the next poll.

**Two feeds added the same evening.** Nine districts named in county records
had never been looked at for a stage. Each was looked at once on 2026-11-15,
under the network rule:

- `hgcd_drought_v1` (Kerr): Headwaters GCD's homepage says "Kerr County is
  Currently in Stage 3 Drought Conditions", with "STAGE 3 Goal: 30% reduction
  in water use" and "Required Practices for Stage 3 Drought". `parse_hgcd`
  reads the stage, and the goal as a required cut (`district_goal`, as
  Blanco-Pedernales' is), at 0.7 for an undated current-stage sentence. The
  district's drought-information page links the release of its downgrade to
  Stage 3, dated October 11, 2023; Kerr's record says so, since the homepage
  carries no date for the reading to be aged by.
- `recrd_drought_v1` (Real, Edwards): Real-Edwards C&RD heads its pages
  "Current Drought Stage: Stage 4", undated; `parse_recrd` reads it at 0.7. The
  district's rules define its boundaries as those of Edwards and Real counties,
  and Edwards' record, which named no district, now names it with the same
  feed.
- **No stage to read:** Neches and Trinity Valleys GCD, Brazos Valley GCD,
  Colorado County GCD, Irion County WCD, Sterling County UWCD and Sutton County
  UWCD state none in their pages' HTML, and Reeves County GCD's robots.txt
  answered HTTP 403, so nothing of its site was read. Each record's feed says
  so, dated.

Through the overlay, a 40-acre well parcel in Real now scores water 30.0 (it was
50.0, the default for a district not read), at confidence 0.70 (0.45), and 43.8
in all (47.8); in Edwards 30.0, 0.70 and 49.0 (53.0); in Kerr 37.5, 0.70 and
45.3 (47.8). On the spec alone no county moves. The overlay applies 12 district
feeds through 2026-11-29.

**Three counties whose records named no district.** A district read live
reached only the counties whose records name it, and three counties a live-read
district covers named none: Bexar and Uvalde, both wholly in the Edwards
Aquifer Authority's jurisdiction, and Caldwell, in part. Their parcels took the
districts from TCEQ's layer as districts not read. Since 2026-11-15:

- **Bexar** names the Authority (countywide, with the San Antonio pool's feed:
  J-17, the pool's index well, is in Bexar) and Trinity Glen Rose GCD (792.5 km²
  of northern Bexar), whose homepage says the District "is still in Stage 2 of
  its Drought Management Plan"; `parse_tgrgcd` (`tgrgcd_drought_v1`) reads it
  at 0.7, undated.
- **Uvalde** names the Authority (countywide) and Uvalde County UWCD
  (countywide; its homepage states no stage). Uvalde is in the Authority's
  Uvalde pool, which `parse_eaa` never reads, so `parse_eaa_uvalde`
  (`eaa_uvalde_v1`) reads the pool's own sentence, "Uvalde Pool is in No Stage:
  0% reduction", against the Authority's schedule for the pool (its rules'
  Table 1, in `data/water/eaa_program.json`: Stages II to V cut 5, 20, 35 and
  44%).
- **Caldwell** names Plum Creek CD (702.3 km²), the Authority (527.5), Gonzales
  County UWCD (292.7; its homepage states no stage) and Barton Springs/Edwards
  Aquifer CD (64.5), with the Authority's and BSEACD's feeds as other counties
  have them.

Through the overlay, a 40-acre well parcel in Bexar now scores water 52.5 (it
was 50.0) at confidence 0.63 (0.45), and 57.6 in all (57.1); in Uvalde 55.0,
0.725 and 52.8 (51.8); in Caldwell 38.7, 0.655 and 52.2 (54.5). Caldwell's
figure is capped by BSEACD's Stage 3 although that district covers 4.6% of the
county: where a parcel's districts are not known, a read district's stage caps
the county's figure whatever its share of the area, as in Hays and Travis. On
the spec alone no score moves, and Uvalde's band narrows from 12.0-91.6 to
18.3-85.3. The overlay applies 17 district feeds.

The gate's and the water score's name matcher (`_same_district`) reads a hyphen
or a slash as a space since the same day. TCEQ's layer writes "TRINITY-GLEN
ROSE" and the district "Trinity Glen Rose"; dropping the hyphen joined two words
into one, and Bexar's new entry matched no district on the layer until the
engine suite's district-reach check said so. Every other name the records and
the layer share carries the same mark on both sides, and none of the layer's
short names is an initialism of a marked name before or after, so no other
match with the layer moves. A hand-keyed initialism now reads the marked words
as words: Barton Springs/Edwards Aquifer CD is BSEACD, not BSACD.

**The districts no county record names.** TCEQ's layer has 75 districts that
no county record names, and a parcel in one of their counties takes them from
the layer as districts not read. Seven have no site in TWDB's directory, four
are on a county's or a city's pages, and nine had refused an earlier look or
answered it without a page of the district's (Brush Country, Lone Star,
Pineywoods, Red Sands, South Plains, Brazoria County, Lost Pines and the two
subsidence districts). On 2026-11-15 the homepage of each of the other 55 was
read once under the network rule (robots.txt first, the records-reader name),
and Medina County GCD's at mcgcd.org with them. One states a current stage:

- `cuwcd_drought_v1` (Bell): Clearwater UWCD's homepage panel, "Current Drought
  Status", says "Edwards BFZ Aquifer: NO DROUGHT" and "Trinity Aquifer: No
  Drought", each as of 11/6/2026, over the District's table of its stages
  (Stage 1: Awareness to Stage 4: Critical), each with the usage reduction it
  recommends, 10 to 40%. `parse_cuwcd` reads each aquifer's status after its
  own label, a stage's cut from the table as voluntary, and the date, at 0.9.
  Bell's record, which named no district, now names it: the District's enabling
  law gives it "the territory located in Bell County" (Special District Local
  Laws Code § 8877.004), and TCEQ's layer has it over 2,813.3 of the county's
  2,823.4 km².
- **No current stage.** Saratoga UWCD's homepage links a PDF on its drought
  stages, and Lower Trinity GCD's links the US Drought Monitor, whose
  classification is not a district's stage; the other 51 that answered, Medina
  County GCD's among them, state none in their HTML. Kimble County GCD's
  robots.txt answered HTTP 403, so nothing of its site was read and it is not
  asked again; Rolling Plains GCD's robots.txt could not be reached. No record
  is written for these: a district not read is what the layer already gives
  their counties.

Through the overlay, a 40-acre well parcel in Bell now scores water 60.0 (it
was 50.0) at confidence 0.90 (0.45), and 59.1 in all (57.1). On the spec alone
no county moves. The overlay applies 18 district feeds.

**A reading past its TTL** is no longer current to the water score either:
since 2026-11-15 it scores no higher than as last read or as never read
(section above).

## Pinning the date

`ACRE_TODAY=2026-07-21 python3 landspec.py` reproduces a past run. Use it for
tests and for reproducing a historical result — deliberately, and visibly. It is
not a way to keep a lapsed fact alive.
