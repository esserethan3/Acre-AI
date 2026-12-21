# Operator actions — what still needs a person

Written 2026-08-26 as "the four things only you can do"; checked against the
repository and rewritten 2026-12-21. `python3 landspec.py` now derives every
county ready with no blocker, Blanco, Hays and Medina among them, so nothing
left here gates a county. Of the four actions, one is done, half of another is
done, and three still need a person, each for the reason given under it.

**Recording what a person confirms.** No person's name or personal address is
stored anywhere: not in the repository, logs or notes, and that includes
officials and staff (`records_requests/water/REPLIES.md` keeps the same rule
for the water letters). A confirmation is recorded by office, channel and date,
with the section it cites: for example "the County Clerk's office, by phone,
YYYY-MM-DD". A page read in a browser is recorded by its URL and the day it was
read.

---

## 1. HTGCD re-verify  (~5 min in a browser · a current moratorium reading for the Hays parcels inside the district)

**Why it still needs a person.** Hays Trinity GCD answers automated requests
with a bot challenge: the `landspec.py` coverage table lists `htgcd_drought_v1`
as BLOCKED, "fetch blocked (HTTP 202 …)". The poller records that as a refusal
and does not ask again, and getting past the challenge is out of bounds
(`docs/spec-freshness.md`, "Current state"). Until the District publishes a
page a poller may read, the reading is refreshed by an ordinary browser visit
from your own machine, or by the District's office answering by phone.

**What it no longer does.** It does not un-gate western Hays. Commit
`957629d3` (2026-08-26, "A stale reading is not an incomplete county") did that
without a fresh reading: a stale *live* reading now starves the one gate that
reads it instead of taking the county out of scoring, and Hays went from 0 to
676 clear value leads that day (the other 65 were measured floodplain).

**What it still does.** The four HTGCD facts (stage, moratorium, curtailment,
and the gate built on them) are still the hand-entered readings of 2026-07-21,
and `landspec.py` lists all four under `stale (past TTL)`. For a well-served
parcel inside the district the moratorium gate says "permit status not
confirmed for Nd (was refusing new permits when last seen)": unknown to callers
that read three values, fail-closed in the rest, the `landspec.py` gate run
included. The water score scores such a reading both as last read and as never
read, keeps the lower, and lowers its confidence. A fresh reading ends all
three. It lasts 30 days (`ttl_days: 30`), so this recurs for as long as the
site stays walled.

1. Open https://haysgroundwater.com/ (the drought banner) and, if posted, the
   monthly Aquifer Health Assessment PDF.
2. Confirm the current stage (last read: Emergency), whether the District is
   still refusing new production and non-exempt well permits, and the
   curtailment (last read: 40% district-wide, 30% in the Jacob's Well zone).
3. **Write-back:** in `county_rules.yaml` → Hays → `groundwater_districts[0]` →
   `live_feed`, set `as_of` on `current_stage`, `new_permit_moratorium` and
   `curtailment_pct`, and on `gates[0]` (`HAYS_HTGCD_MORATORIUM`), to the day
   of the check, changing a value only if the District changed it. A reading
   given by the District's office rather than its site goes in the `note` as
   "the District's office, by phone, YYYY-MM-DD": the office, not whoever
   answered.
4. `python3 landspec.py`: the four Hays lines leave `stale (past TTL)`, and the
   gate run's Hays line states the moratorium instead of "not confirmed". While
   the moratorium holds, the gate still excludes well-served parcels inside the
   district. That is correct, and district-scoped: eastern Hays parcels in
   BSEACD/EAA territory score regardless.

## 2. The Travis email  (~5 min to send · lot yield on centralized-groundwater tracts in western Travis)

**Why it still needs a person.** It asks Travis County TNR (Development
Services intake) for a written interpretation, and it goes out from your own
mail: nothing is sent until you say so. Nothing in the repository records it
being sent. `county_rules.yaml` → Travis still lists the
"conjunctive-vs-disjunctive reading of 3ac/÷4 rule" under
`completeness.blocking_unverified`, and the rule's note still says "Confirm
with county". It has never gated readiness: Travis derived ready when this
page was written, and still does.

**What the answer decides.** On a tract served by centralized groundwater,
whether the 3-acre minimum and the acreage ÷ 4 cap both apply (acreage ÷ 4
lots: 10 on 40 acres) or either one suffices (acreage ÷ 3: 13 on 40). The
repository reads it both ways today. The engine's yield takes the generous
reading: `yield_bound` divides by the rule's 3.0 and never reads its
`density_formula`, so 40 acres gives 13 lots. The rule's note and the
presentation's lot rules (`platform/portal/present.py`) take the conservative
one (÷ 4). The 5-acre floor on individual wells is a separate rule and is not
in question.

Ready to paste. The 2026-08-26 draft asked about a tract "on individual
wells", but the 3-acre/÷ 4 rule is the centralized-groundwater one, so this
version asks about that:

> Subject: Interpretation request — single-family subdivision minimum lot
> size over the Trinity/Edwards, centralized groundwater
>
> I'm evaluating unplatted acreage in western Travis County for a possible
> subdivision application and need to confirm how the county applies its
> minimum-lot-size standard for lots served by a centralized groundwater
> system over the Trinity/Edwards aquifers.
>
> The standard is stated as a 3-acre minimum lot size on centralized
> groundwater, with total lots not exceeding total acreage divided by four.
> For a 40-acre tract on a centralized groundwater system: is the controlling
> read (a) BOTH conditions — 3-acre minimum AND at most 10 lots — or
> (b) EITHER condition?
>
> Could you point me to the section of the current standards this comes
> from, and confirm which reading the county applies at plat review? A
> written reply is appreciated so I can keep it in the project file.

**Write-back:** in `county_rules.yaml` → Travis, the `centralized_groundwater`
lot rule:

- *Both:* set `min_lot_acres.value: 4.0`, with `stated_min_lot_size: 3.0` and
  `max_density_divisor: 4`. `value` is what yield divides by, as in Blanco's
  rules. `density_formula`'s `min(…)` stays.
- *Either:* `value` stays 3.0; set `density_formula` to
  `max_lots = floor(gross_acres / 3)`.
- Either way, replace the note's "Confirm with county…" sentences with the
  answer, recorded as "Travis County TNR, by e-mail, YYYY-MM-DD", the reading,
  and the section the reply cites: the office, not whoever signed it. Keep the
  word "Confirm" out of the new note, since the presentation marks the reading
  open for as long as the note contains it. Then take the item out of
  `completeness.blocking_unverified`.
- The reply itself stays in the mailbox it came to, because it carries names,
  signatures and addresses. A copy under `sources/travis/` (none exists yet)
  keeps only the office, the date, the section and the operative sentences.

## 3. Broker calibration  (~1 hr of a broker's time · the only outside check on the engine's ranking)

**Why it still needs a person.** Only someone who prices Hill Country land can
sort the parcels. The tooling is built and blind by design. It has not been
done: the repository records no broker's answers and no calibration run, and
the two hand-keyed reference parcels in `landbacktest.py` are still
placeholders with `verified=False` (every run says so).

The 2026-08-26 steps asked for a 0–100 read and named a `--score-responses`
option the tool does not have. The packet has asked for buckets since it was
built (`34392f64`), and its answers are scored by
`platform/etl/calibration_score.py` (`1b5429e8`). From the repository root:

    python3 platform/etl/calibration_packet.py --county Burnet --n 10 --raw <the county's Regrid export>

It reads the licensed county file `cad_local/Burnet.json` (not in git) and
writes two files under `contacts/` (which git ignores):
`Burnet_calibration_packet.md` for the broker, with no scores in it, and
`Burnet_calibration_key.json`, the engine's answers, which you keep. For each
parcel the broker circles one bucket (CHASE, LOOK, PASS, or NO for "wouldn't
touch it"), adds a line on why and, if they would buy, a rough price per acre.
Put the answers in a CSV (`packet_index`, `bucket`; `human_score` and
`outcome` optional) and score them:

    python3 platform/etl/calibration_score.py --key contacts/Burnet_calibration_key.json --answers contacts/Burnet_answers_YYYY-MM-DD.csv

**Rank agreement is the result:** whether the engine orders parcels the way
someone who knows the ground does. It comes with a permutation p-value, a
bootstrap interval, concordance and the two baselines the engine must beat
(acreage alone and the bulk score). Ten parcels give a wide interval, and "no
clear difference" is a finding. Band coverage needs a 0–100 human score and is
reported only where one is given; low coverage there is a lying band. The run
lands in `runs/<date>_calibration_Burnet.json`, and the protocol is
`platform/docs/calibration-protocol.md`.

**Recording it:** name the answers file by county and date, never by the
broker, because the run file keeps its path. The answers hold the bucket, the
line on why and the price, not who gave them. The two hand-keyed references
are an optional second path: a broker's 0–100 read goes in `human_score` with
`verified=True`, and the `note` says "a Hill Country broker's read,
YYYY-MM-DD".

---

## Done since 2026-08-26

**The Blanco call: done 2026-08-26, no call needed.** The adopted text turned
up on the county's own site the day this page was written. It is a different
file from the two drafts ("…approved by CC.pdf" under `page/0125/2026`, linked
from the county's Development page), its cover lists the Commissioners' Court
approvals through January 23, 2024, and the word DRAFT appears nowhere in its
132 pages. §300.180, §300.190 and Table 300.240 were read from it (by OCR of
the page images, since its text layer does not extract). Both Blanco lot rules
are now `VERIFIED` as `primary_ordinance`, with that file as `source_url`:
`county_rules.yaml` → Blanco → `lot_size_rules`, commit `68af18b3` ("Blanco
verified against the adopted ordinance — the last gated-out county opens").
Blanco went from 0 to 427 clear value leads. No call and no records request
are needed. Two leftovers are desk work, not a person's. The adopted PDF is
cited by URL but not archived under `sources/blanco/`, which holds only the
drafts. And the same entry's `platting.version_ambiguity` is still `IN_FLUX`,
with a note ending "One phone call closes this": it was written before
`68af18b3`, and it is not a call to make.

**Medina's stage (the second half of the old HTGCD item): done, no browser
visit needed.** The page sent you to Medina County GCD's site, but the path it
named, `counties → Medina → groundwater_districts[1] →
live_feed.current_stage`, is the Edwards Aquifer Authority's stage, not Medina
County GCD's.

- `957629d3` stopped a stale live reading from counting against readiness.
  That reading was Medina's one blocker; recomputed at that commit, Medina
  derives ready.
- The EAA stage is a machine's to refresh: `eaa_cpm_v1` is live (last polled
  2026-11-15). Its hand-entered copy in `county_rules.yaml` still dates from
  2026-07-21 and still prints under `stale (past TTL)`. Refreshing it takes a
  poll (`python3 landfeeds.py --only eaa_cpm_v1 --write`) and a desk edit, not
  a person.
- Medina County GCD has moved: medinagwcd.org redirects to mcgcd.org, which
  answers and states no drought stage, so `medina_gcd_v1` stays unregistered
  with nothing to read (commit `f3e091d1`; `docs/spec-freshness.md`, "Current
  state").
