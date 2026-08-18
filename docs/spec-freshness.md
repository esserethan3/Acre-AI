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

## Current state

Three of thirteen feeds are live: `bseacd_drought_v1`, `eaa_cpm_v1`,
`ctgcd_drought_v1`. Of the rest:

- **`htgcd_drought_v1` (Hays Trinity)** — blocked by a bot challenge. Needs
  either a parser against a different endpoint or periodic manual re-verification.
  This is the highest-value one: it gates an entire county.
- **Ten parser_ids are declared in the spec with no parser implemented** —
  `swtcgcd`, `bpgcd`, `hcuwcd`, `cowcreek`, `bcragd`, `medina_gcd`, `evergreen`,
  `comaltrinity`, `guadalupe_gcd`. They report `no parser registered`. Their
  districts run on hand-entered values.

`medina_gcd_v1` has `url: None` in the spec, so it cannot be polled even once a
parser exists.

## Pinning the date

`ACRE_TODAY=2026-07-21 python3 landspec.py` reproduces a past run. Use it for
tests and for reproducing a historical result — deliberately, and visibly. It is
not a way to keep a lapsed fact alive.
