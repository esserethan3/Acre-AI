# Spec freshness — how facts expire, and how to see it coming

The engine's two standing rules are *re-verify on TTL* and *unknown lowers
confidence*. Both are enforced by a very small amount of code, which means both
can be switched off by a very small mistake. This is how to check they are on.

```bash
python3 landspec.py          # spec health, expiring facts, live feed coverage
python3 landfeeds.py         # poll the district feeds (add --write to save)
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

## Current state

Five of thirteen feeds are live: `bseacd_drought_v1`, `eaa_cpm_v1`,
`ctgcd_drought_v1`, `bpgcd_drought_v1`, `hcuwcd_drought_v1`. Of the rest:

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
  moves). **`evergreen_v1`** serves static HTML that publishes no stage at all.
  **`cowcreek_drought_v1`** began returning 403 on 2026-08-27 after answering
  earlier the same day.
- **`htgcd_drought_v1` (Hays Trinity)** — still blocked by a bot challenge.
  Defeating it is out of bounds; the cure is an official endpoint, an ordinary
  browser poll from the operator's machine, or dated manual entry. Its staleness
  no longer excludes the county — see the starved-gate handling in
  [platform/docs/value-leads.md](../platform/docs/value-leads.md).

**Known inconsistency, next on the list:** `run_gates` now reports
`GCD_PERMIT_MORATORIUM` as UNKNOWN when its reading is past TTL, but
`score_water` still applies the stale moratorium as a hard 5.0 floor. The gate
and the score therefore disagree about Hays. Fixing it moves water scores for
every Hays well parcel, so it wants measuring rather than bolting on.

## Pinning the date

`ACRE_TODAY=2026-07-21 python3 landspec.py` reproduces a past run. Use it for
tests and for reproducing a historical result — deliberately, and visibly. It is
not a way to keep a lapsed fact alive.
