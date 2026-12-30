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
fact that lapses ends the lot count in its county on the day it does, so this
window is the time you have to re-verify it against the primary source. Reading
about it after the fact is too late; that is why the audit reports forward as
well as backward. To look further ahead, set the day:
`ACRE_TODAY=2027-03-01 python3 landspec.py` lists as stale what lapses by then.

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

## The reading of 2026-12-29: the county rules that would have lapsed together

Each of the first thirteen counties held a blocking fact read on July 21, 2026, and a blocking fact without a time of
its own lasts 180 days. So on 2027-01-18 Travis, Hays, Blanco, Burnet, Gillespie, Kendall, Real, Bandera, Medina,
Atascosa, Comal, Williamson and Guadalupe would have lost their lot counts in one day, and the other 241 counties
theirs between 2027-02-23 and 2027-03-09. Their documents were read again instead.

**What a lapse does.** The county's own lot rules are set aside until somebody reads them again. The vetting pass clears
no tract there, the value screen marks its lot counts "floors, not law", and the published map no longer leaves out a
tract that makes no lot. A tract's page keeps a score, but without a lot count or a required price: the money part falls
back on its placeholder of 25, so the score can even rise by three points where the lots did not pay. A groundwater
district's minimum tract still counts, and in Burnet the lots are then counted by that alone. The page and the API say
which it is, and on what day the rules were last read.

**What a renewal asks.** A fact gets a new `as_of` only where its document answered again, with the same bytes or as a
newer edition that says the same, *and* the county's own page lists no newer document that nobody has read. That an
address still answers shows only that the file is still there. Where the site refuses a program or the document is gone,
nothing is renewed, and the fact lapses on its day. A program looks for both now (next section); it leaves `as_of` alone
and keeps the day beside it.

**What was read.** The regulations of nineteen counties in the edition their own pages list (Travis, Blanco, Burnet,
Gillespie, Kendall, Bandera, Medina, Atascosa, Comal, Guadalupe, Wilson, Hill, Grayson, Hood, Brazoria, Cherokee,
Calhoun, Midland, Ector); the rule books of the groundwater districts behind their figures; LCRA's watershed ordinance;
and the State's law at the legislature's own site. 301 of the file's 1,066 facts carry that day. 133 of them are the
certificate that groundwater suffices (Local Government Code 232.0032), a blocking fact in as many counties' records:
127 now read in the statute itself, six in the county's own regulations.

**The quotations are cut by program**, not typed. `sources/<county>/NAME.excerpt.txt` holds each passage under its
page number, with the document's address, the day, its pages and its sha256. `test_etl.py` looks up every quotation of
that day in those files. It compares the letters and leaves out the blanks, because a PDF's text layer sets blanks
inside words now and then. A verified fact read on or after that day has to name its passage, or the suite refuses it.

**What a new date alone would have hidden.** Five counties had a newer edition than the one on file: Blanco (October
13, 2026), Calhoun (October 14, 2026), Kendall (amendments through November 10, 2026), Midland (September 21, 2026) and
Wilson (April 13, 2026). For Travis the file had rested on a web page and not on the code, for Guadalupe on an address
that serves an older edition, for Hill, Hood, Brazoria and Cherokee on no lot rule of the county's own. Lot minimums
moved in six counties:

| County | Until 2026-12-29 | Now | Rests on |
|---|---|---|---|
| Wilson | 2 acres on wells, 1 on public water | 1 and 0.5 | the State's floor: the edition of 2026 sets no lot size of its own, and asks for proof of water instead |
| Hill | 2 on wells (its groundwater district), 0.5 on public water | 1 net acre for every lot; the district's 2 acres still hold for a well | the county's ordinance of 2019, which had not been found |
| Grayson | 1 on wells | 1.5 (1 only where every septic system is of the drip kind) | its septic order of April 19, 2022 |
| Hood | 0.5 on public water | 1 home an acre | its Section I of March 10, 2026 |
| Calhoun | 0.498 on public water | 0.5 | the State's floor: the edition of 2026 sets no lot size of its own |
| Travis | nothing on public water, and so no lot count | 1 with a septic system | County Code 448.032(b) |

Rules that hold in every county had been entered in the few counties that print them, and scored there: the divisions
that need no plat, the right to keep the rules in force on the first filing, no preliminary plat as a condition. They
now stand once, in `state_rules`, and score nothing. Two ways around the plat that the file had held open were bills of
2025 and never became law: a condominium declaration in place of a plat, and a wider rule on gifts among relatives in
border counties. And 107 counties' notes on the groundwater certificate named the wrong paragraph of the statute.

**What still lapsed after that day:** Hays on 2027-01-18, Real and Williamson on 2027-02-04, whose documents no
program can fetch, and 126 other counties between 2027-02-23 and 2027-03-09. The next section says what came of them.

The other 125 run to June 2027 or later. A live drought stage has its own 30 days and takes no county out.

A county whose rules lapse fails no test, since the calendar is no fault of the change under test: `test_etl.py` names
it and goes on. `python3 landspec.py` lists what lapses within 14 days.

**Sites that refused a program that day**, with 403 for the robots.txt or for the page or with a check of the reader's
browser, stand on the crawlers' shared record since 2026-12-30 (`data/crawl/site_refusals.json`, 35 of its 58
entries), and no crawler asks them again. Closed to programs by their robots.txt: the document pages of Bell County's
health department, of Bosque and Hale counties, of Harris County's engineering department and Hood County's
`documents-on-demand` site. A person with a browser may open any of them.

## The program that asks again, and the reading of 2026-12-30

Most county rules do not change in half a year, and nobody reads 180 documents again to find that out.
`platform/bulk/check_county_sources.py` asks for the document behind each blocking rule and says whether it is still
what the county publishes:

```bash
python3 platform/bulk/check_county_sources.py --due 60   # the rules that lapse within 60 days
python3 platform/bulk/check_county_sources.py --list     # what a person has to open; asks nobody
```

**What confirms a reading.** Two things on the same day. The document comes back with the very bytes that were read; a
web page with every passage on file standing in its text. *And* the pages on which its publisher lists the rules
answer, list it, and list no other document of rules that nobody has looked at. A scan that the record names as unread
is one of those. The State's codes need no such page: what the legislature prints is the code in force.

**What it changes.** No figure. The day goes into `data/crawl/county_rule_checks.json`; `landspec.load` lays it beside
the fact as `confirmed`, and the fact's age counts from the later of the two days. `as_of` stays the day on which
somebody read the words. Pages, memos and the API tell both: "2026-08-29, unchanged 2026-12-30". A document that was
refused, is gone or has changed confirms nothing, and `--list` says so in words.

**What a person adds.** `--page "Bell County" URL` puts on file a page on which a publisher lists its rules. `--settle
"Bell County" URL "why"` says of a listed document that it touches no figure (an application form, a fee sheet, an
older edition); that holds as long as its bytes stay the same. The program asks robots.txt first, one request at a
time to a site, and never a site that refused.

**Its first run** took 13 minutes on 2026-12-30. It asked the 115 publishers behind the rules that would lapse within
125 days for 129 documents. 84 came back as they were read and with nothing unread beside them; 79 publishers stand
whole, and 183 facts carry the day. 49 other listed papers had been looked at before and are settled with a reason.

**Newer editions were read instead of confirmed:** Fannin (December 8, 2026), Navarro (October 7, 2026), Collin
(October 5, 2026), Hardin (October 2026), Liberty (August 2026), Washington (March 31, 2026, a mended print), Callahan
(March 23, 2026), Wood (2026), Austin (December 22, 2025), Trinity (December 24, 2024), Ellis (its septic order of
February 6, 2024) and Cameron (July 5, 2022). With them came the bond and upkeep terms of these counties and of
Victoria. Lot minimums moved in four counties:

| County | Until 2026-12-30 | Now | Rests on |
|---|---|---|---|
| Trinity | 1 acre on a well, 0.5 on public water | 2 and 1; 0.5 with an organized sewer | its regulations of December 24, 2024 |
| Goliad | 2 acres on a well | a lot to every 4 acres of the whole, none under 2 | its Exhibit C, C 6, on file all along and read as 2 |
| Montague | 0.5 on public water | 2, public water or not | its septic office's sheet of September 12, 2025 |
| Van Zandt | 0.5 on public water | 1, whatever the water | its septic application of 2026 |

The orders behind the last two sheets are scans that nobody has read, so the permitting office's own statement of its
rule is cited (`primary_agency`). Austin and Harrison are rewriting their rules (`platting.amendment_in_progress`):
that takes 18 points off the entitlement part of a lots score, 3.6 off the whole, until the new rules are in force.

**The septic offices were asked too**, since a county's septic order can ask more than its subdivision book says; that
was Montague's case and Van Zandt's. Every septic paper and page that the sites of 117 counties link to was looked at
where a program may open it: 283 were asked for that night, beside 99 read before. No other one contradicts a lot size
on file. 39 of them are scans; those that are a county's own order are named in its `completeness`.

**No official is named in the file any more.** The notes of thirteen counties named a county official or an inspector.
The names are out, and `test_etl.py` refuses a title followed by a name.

**What still lapses: 36 counties**, each for something that only a person can open. The other 218 keep theirs at least
until 2027-06-13.

| What stands in the way | First day without a lot count |
|---|---|
| The county's site refuses programs | 2027-01-18: Hays; 2027-02-04: Williamson; 2027-02-26: Johnson, McLennan, Parker; 2027-02-27: Kaufman; 2027-03-01: Brazos, Erath, Orange; 2027-03-02: Dallam |
| The rules, or a paper listed beside them, are closed by a robots.txt (Walker's asks for 300 seconds between requests) | 2027-02-26: Bell, Harris, Montgomery; 2027-03-01: Walker; 2027-03-02: Bosque; 2027-03-04: Kerr |
| A paper that the county lists is a scan, or stands in a viewer, and nobody has read it | 2027-02-26: Taylor; 2027-03-01: Bastrop, Brewster, Polk, Young; 2027-03-02: Chambers, Concho, Freestone, Gonzales, Lynn, Mason, Red River, San Saba, Smith |
| The document is gone from its address, or no page lists it any more | 2027-02-04: Real; 2027-03-01: Bee, Falls; 2027-03-02: Bailey |
| The rules rest on TCEQ's records server, which did not answer | 2027-03-04: Reeves, Winkler |

`--list` prints each address. A person who has opened one of them reads it into the record, or settles it.

## Pinning the date

`ACRE_TODAY=2026-07-21 python3 landspec.py` reproduces a past run. Use it for
tests and for reproducing a historical result — deliberately, and visibly. It is
not a way to keep a lapsed fact alive.
