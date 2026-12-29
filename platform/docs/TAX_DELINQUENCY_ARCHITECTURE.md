# Property-tax delinquency: architecture

How ACRE learns that a Texas parcel is behind on its property taxes, and what
it is allowed to say about it.

## Why this is 254 separate problems

There is no statewide delinquent tax roll in Texas. Property tax is levied by
thousands of taxing units and collected by county tax assessor-collectors,
consolidated collectors, school and city tax offices and contracted portals,
each with its own file, identifier and vocabulary. So this layer is a
**registry of 254 counties** plus a small set of generic parsers, not one
importer.

The registry — `data/tax_delinquency/sources.yaml` — is the source of truth
and the checkpoint. Research across 254 counties is not one sitting; a run
picks up whatever is still `NOT_RESEARCHED` and never restarts at Anderson.
It is seeded from `county_rules.yaml`, which the engine already keeps for
every county, so the county list and FIPS cannot drift from the rest of the
system.

## The rule that governs everything

**Delinquency must be asserted by the source. It is never inferred from an
unpaid balance.**

A bill can be unpaid and not yet delinquent, split into instalments under Tax
Code 31.031, deferred under 33.06, or under protest. So a record becomes
`DELINQUENT` only under one of three **named** rules, declared per county and
justified by that county's evidence:

| rule | means |
|---|---|
| `rows_are_delinquent` | the file IS the delinquent roll, and the county says so |
| `flag_column` | an explicit per-row delinquent indicator |
| `past_due_date_with_balance` | the county documents this reading of its own file |

There is deliberately no expression language. An arbitrary expression is an
arbitrary claim about somebody's debt.

On Dallas's weekly file this leaves 3,859,462 of 5,245,709 rows as `UNKNOWN` —
correctly, because the county asserts nothing about them.

## "No delinquency found" is not "taxes are current"

A delinquent roll lists accounts that owe. A parcel absent from it has two
possible explanations the file cannot separate: the taxes are paid, or the
account is not covered by this collector's roll. So the status vocabulary has
**no `CURRENT` that a pipeline can reach on its own**:

```
UNKNOWN  →  NO_DELINQUENCY_FOUND  →  DEFERRED  →  DELINQUENT
                                              →  DELINQUENT_TAX_SUIT
                                              →  DELINQUENT_FORECLOSURE
                                              →  DELINQUENT_TAX_SALE
```

A parcel's standing is the **worst** among its records, never the best: one
taxing unit in suit makes the parcel's standing a suit however current the
other five are.

A parcel with no delinquent record is not written to the parcel file at all.
Absence is a **county-level** fact carried by the registry's status, not a row
asserted against each of 690,295 parcels.

## Two layers, and a wall that is structural

```
DelinquentRecord      restricted (cad_local/, gitignored)
  may carry owner name, mailing address, situs, legal description
  because the MATCHER NEEDS THEM for match levels 3-5
        │
        │  schema.summarise()  ── the only door
        ▼
ParcelDelinquency     publishable
  counts, years, money, status, provenance
  NO OWNER FIELDS AT ALL — not redacted, absent from the type
```

The wall is a type boundary rather than a redaction step because a redaction
step is something a future caller forgets. `schema.PII_FIELDS` is named so
validators can assert the absence rather than trust it, and `aggregate.write`
refuses to write a parcel file that carries one. Persisted detail rows go
through `stream.detail()`, which redacts: owner identity has done its job by
match time and is not written to disk.

This is the same rule the rest of ACRE follows — owner names, mailing
addresses, situs and legal descriptions never reach an index, a memo, a map
product or an answer.

## Matching: a false match is worse than a missed one

| level | evidence | confidence | auto-attaches |
|---|---|---|---|
| 1 | normalised account == parcel apn | EXACT | yes |
| 2 | county crosswalk | EXACT, or HIGH where the crosswalk says so per key (Denton's completed keys) | yes |
| 2b | the district prop_id read out of the collector's account by a measured registry rule (`sale_list.mvba_account_form`: Freestone's MVBA sheet writes 46729000001 for prop_id 46729) | HIGH — `account_rule`, a rule the county did not state | yes |
| 3 | legal description, unique in county | HIGH | yes |
| 4 | situs address, unique in county | MEDIUM | **no** |
| 5 | owner name AND a property key | LOW | **never** |
| 6 | spatial | — | not implemented; no source read so far publishes a coordinate |

A key resolving to two parcels attaches to **neither** and is counted as
ambiguous. Owner name alone is not a level: a landowner holds many parcels, so
the name says nothing about which one carries the debt. Levels 4 and 5 are
recorded on the record but leave `parcel_id` unset unless a county is
explicitly opted in with `attach_below_high`.

Matching is a hash join built once per county — 5.2M rows against 693,556
parcels is O(n+m), not the 3.6 trillion comparisons the nested loop invites.

**The denominator is the county's, not ours.** Tarrant's Rec.DAT carries no
property type; only Master.dat says whether an account is real property (roll
code 01) or personal, mineral, VIT or other. On the 2026-09-03 snapshot the
master roll holds 2,755,543 accounts, 898,726 of them real, and 640,112 of
those map to an ACRE parcel. A match rate over every receivable row counted
1.86 million accounts that never could name a parcel and read 27.7%. So a
crosswalk builder that reads the master roll writes its list of real accounts
into the crosswalk (`real_accounts`), and `match.split_by_master` EXCLUDES a
record whose account is on neither the map nor that list before matching —
counted on the QA report as `excluded_not_real_by_master`, never reported as
an unmatched parcel and never dropped silently. The match rate the gate judges
is then attached over real-property rows. Two consequences are handled: the
collapse check compares rows READ rather than rows parsed, so the first run
that excludes ten million rows of the same bytes is not mistaken for a
truncated download; and that first run's balance is not compared to the
previous run's, which counted mineral and personal debt, but named as
incomparable and compared again the next week.

**Two statements of one join, compared.** Tarrant's map-block-lot reached
640,112 real accounts. The appraisal district's own roll export prints its
Account_Num beside the GIS_Link that is the StratMap id, and the tax office's
account is that number with leading zeros — equal on 98.3% of the pairs the
map-block-lot had made. The builder reads both for every real account: where
both name a parcel they must agree (629,077 do; 1,332 do not and are
dropped), where one speaks it stands (72,119 by the district's table, 9,703
by map-block-lot). 710,899 real accounts map — 79.1% — and 99.31% of ACRE's
Tarrant parcels are reachable. The 187,827 still outside are mostly accounts
the district's 2025 certified export does not list and whose map prefix
StratMap does not know; a newer export is the next lever, not a looser rule.

## Account numbers

`source_account_number` is preserved verbatim, always. `normalized_account_number`
is derived for matching, and normalisation is **county-aware**: stripping
dashes is right for Bexar's `04007-002-1920` and would merge `12-345` with
`123-45` somewhere else. A county whose rule has not been read off its own
file gets the conservative treatment (case only), which can never merge two
distinct accounts.

Real property is separated from the rest either by the account's own prefix
(`account_prefix_filter` — Collin's R/P/M) or by the county's property-class
column (`property_type_filter` — Cameron's R/P/MH/M/SPE). Both **exclude**
rather than **reject**: a business's personal-property debt and a mineral
account's debt must never attach to a land tract, and counting those rows as
parse failures once made a working parser fail its own QA at a 70% reject
rate. A mobile home is excluded with them — it is taxed as personalty, and its
debt belongs to the home and not to the tract it stands on.

## Money

`Decimal`, never float. A tax balance is a legal quantity and binary floating
point drifts by cents across 18,000 accounts. Counties that write amounts as
zero-padded integers with implied decimals declare `implied_decimals`: Dallas's
`LEVY` of `00000002003` is **$20.03**, and reading it as $2,003.00 would
overstate every row in the file by a hundredfold.

A source that publishes a **levy and a payment** rather than a balance declares
`base_tax_paid`, and the base still owed is the subtraction its own layout sets
up: Cameron heads its per-entity columns BASETAX DUE and BASETAX PAID while
every other money column in the same block is headed BALANCE. An overpayment
stays negative rather than being clamped — a credit is a real fact about an
account.

## One row per taxing unit, even when the county writes one row per account

Two counties publish the same fact in opposite shapes. Collin writes one
fixed-width record per account **per year per taxing unit**. Cameron writes one
3,082-byte record per account **per year** and packs twenty fixed 118-byte
taxing-unit blocks inside it — entity code, base tax due, base tax paid,
penalty/interest balance, attorney-fee balance, five additional amounts —
starting at offset 722. Six blocks is its commonest row; eleven is the most
seen.

A county config declares that shape with `repeat_block: {start, stride, count,
anchor, fields}` and the fixed-width reader expands one line into one row per
populated block. Two things follow, and both matter:

- **Taxing-unit detail survives.** A parcel owing a school district and a
  drainage district keeps both rows, and `dedupe_key` — which already includes
  the unit — tells them apart.
- **Nothing is double counted.** Cameron publishes no account-level total to
  add on top of the blocks, so an account's balance simply *is* the sum of its
  unit rows, computed once by the parcel fold. A file that *did* publish a
  total would map `total_due` and leave `total_from_parts` off; the two are
  mutually exclusive by design, because adding a published total to the parts
  that make it up is the double count this layer exists to avoid.

Line numbering follows: a record's `raw_record_reference` is `line.block`, so a
disputed figure resolves to one byte range rather than to a line holding twenty
of them. And `source_record_count` counts the county's LINES while
`parsed_record_count` counts our records — Cameron's 336,882 lines become
1,799,518 records, and reporting the second number as the first would quietly
restate how much we made out of the file as how big the file is.

## Which years a combined roll is allowed to call delinquent

Cameron titles its file **"Tax Current Year and Prior Year Delinquent"**, and
the file is exactly that: the prior years carry a balance on essentially 100%
of their rows, while the current year is the whole roll with 91% of it paid.
The `prior_year_with_balance` rule reads only the part the county calls
delinquent — a row is delinquent when its tax year is strictly older than the
config's declared `current_tax_year` *and* something is still owed. A
current-year row owing money stays UNKNOWN, because the county has not called
that year delinquent and this layer does not call it for them.

The county's own summary workbook settles the question rather than leaving it
to judgement: it publishes DELDUE and CURDUE per account, and the parser's
prior-year total equals DELDUE **to the cent on 31,431 of its 31,753 accounts**.
The 2025 balances are in CURDUE.

`current_tax_year` is a declaration that goes stale in the direction of
silence — when the roll advances, the newly prior year stops qualifying and a
year of debt would disappear with nothing failing — so a file carrying a year
beyond it is a hard QA stop, not a warning.

## The milestone: 254 researched, zero NOT_RESEARCHED

**Statewide means statewide.** Delinquency V1 is not finished when the big
markets are done; it is finished when every one of the 254 counties has been
looked at and ends in a state somebody can defend:

    CONFIRMED_AUTOMATED · CONFIRMED_DOWNLOAD · CONFIRMED_API
    CONFIRMED_PORTAL · PARTIAL · RECORDS_REQUEST_REQUIRED · BLOCKED

Every county carries a documented source trail, a vendor classification, an
acquisition method, a usefulness assessment and a next action. **NOT_RESEARCHED
= 0** is the target, and nothing else is a substitute for it.

That is deliberately NOT the same as the county being ingestible, so the
dashboard reports two numbers that must never be quoted as one:

    RESEARCH COMPLETENESS   researched / 254. Harris being portal-only does
                            not stop Texas from being fully researched — it
                            means Harris needs a better acquisition path.
    MACHINE-READABLE        automated + download + API, as a share of counties
                            AND of ACRE's parcels.

The parcel-weighted figure is the commercially meaningful one and the two
diverge sharply: working the largest counties first means a small share of
counties can be a large share of the state's parcels. `cli.py status` prints
both, and the coverage doc leads with them.

Once NOT_RESEARCHED reaches zero the project changes shape — from discovery to
**conversion**: turning PORTAL, PARTIAL, RECORDS_REQUEST_REQUIRED and BLOCKED
counties into automated sources, which is where the vendor families pay off.

**It reached zero.** 254 / 254 researched, 100% of ACRE's 12,122,481 parcels;
14 counties machine-readable (5.5% of counties, 28.4% of parcels), 6 ingesting.
225 RECORDS_REQUEST_REQUIRED, 8 CONFIRMED_DOWNLOAD, 6 CONFIRMED_AUTOMATED,
6 PARTIAL, 6 BLOCKED, 3 CONFIRMED_PORTAL. The two numbers are 100% and 5.5%,
they are far apart on purpose, and neither is the other.

**And the vocabulary is enforced now.** Running the registry's own validator at
the end of that work returned 13 problems across five counties — hand-written
values like `DOWNLOAD` for `BULK_DOWNLOAD`, and invented words (`LEVY_ONLY`,
`SALE_TAIL_ONLY`, `NOT_IN_FILE`) that no other county could carry. The quality
block exists so counties can be COMPARED, so a word only one county can hold is
worthless, and nothing had ever failed on them. Most were saying something the
vocabulary already said. One named a real gap and is now a word:
`SOURCE_IS_LEVY_ONLY`, the counterpart of `SOURCE_IS_DELINQUENT_ONLY`, for a
source that is the roll as BILLED with no collections position in it at all.
`access_status` also means one thing now — a route to a machine-readable bulk
file — so a county publishing only PDFs is `NONE_FOUND` whatever else it prints.
The suite asserts the committed registry validates clean.

**A refusal is not necessarily permanent.** The rule on a 403 stands: the host
is left alone and nothing about the county is claimed from it. But that rule
does not say whether the refusal will still be there tomorrow, and three
counties that read ZERO pages on the first sweep all answer now. Asked once
more — same environment, no headers, no tricks — four of the six BLOCKED
counties answer as well, and Comal's 503 turns out to have been a site move
rather than an outage. BLOCKED is 2, not 6, and the two that remain refuse on
the same paths they refused before. Re-asking is not working around a refusal;
it is finding out whether there is still one.

## Seven counts, kept apart

"254 researched" was once quoted as if it meant 254 ingested, and a green
suite as if it meant statewide data. Neither follows. `registry.pipeline_counts`
measures seven stages, each from a **different artifact**, and infers none of
them from the stage before:

| Stage | Measured from |
|---|---|
| Researched | `research_status` in the registry is not NOT_RESEARCHED |
| Acquisition method verified | `research_status` is CONFIRMED_* — a bulk file, an API or a per-account portal was seen to work. A portal counts here and nowhere below |
| Data acquired | a successful fetch in `cad_local/.delinquency.json`, or bytes retained under `cad_local/raw/tax_delinquency/<fips>/` |
| Ingested | a QA report in `reports/tax_delinquency/<fips>_qa.json` with parsed records |
| Reconciled | that report's `reconciliation.ok` — our totals equal a figure the county itself states, to the cent. `NO_AGGREGATE_PUBLISHED` is not this |
| Parcel linkage verified | the report is `publishable`: the match gate passed and records attached by a verified identifier |
| Results available in ACRE | the county's index parquet carries `parcel.tax_delinquency_checked` on at least one parcel **and** artifact → county file → index are in that order of age. Any break names the link and the command that mends it |
| Awaiting records, blocked or needing refresh | RECORDS_REQUEST_REQUIRED, BLOCKED, the last fetch failed, or the source date is past the county's `max_age_days` |

A county may sit in several rows: Williamson is in the first six; a
CONFIRMED_AUTOMATED county whose file has aged past its limit is both
*ingested* and *needing refresh*. Freshness therefore travels beside status
(`freshness.source_date`, `days_old`, `max_age_days`, `stale`, `last_fetch`)
and is never folded into it. Two rows read licensed, gitignored artifacts —
the retained bytes and the search index — and where those are absent (CI, a
fresh clone) the count is reported as *not measured here*, never as zero.
`cli.py status` prints the seven; `cli.py coverage` writes them with a
per-county table of where every county with bytes on hand stands.

## Making each county cheaper than the last

Twenty-one counties researched one browser tab at a time is a rate that never
finishes 254. Three pieces exist to change the slope, and none of them is
allowed to decide anything:

**`directory.py` — the statewide seed.** The Texas Comptroller publishes, for
every county, the tax assessor-collector's name, phone, email and website, the
appraisal district, the collecting unit, and the full list of consolidated
taxing units served. One harvest fills that in for **all 254 counties and
2,253 taxing units**, which is most of what a person used to spend the first
twenty minutes of a county finding. (The URL form is lowercase with every
separator removed — `elpaso`, `fortbend` — and Dimmit's page doubles the T.)

**`discover.py` — leads, not answers.** It reads a county's tax-office entry
points and the data-shaped links on them, at most 22 pages, one every two
seconds, and classifies what it saw:

    DISCOVERY_HIGH    a downloadable file whose own name says delinquent
    DISCOVERY_MEDIUM  a data-ish file or endpoint that does not
    PORTAL_ONLY       an account-search portal, no bulk route seen
    SALE_ONLY         tax-sale material only — the tail, never coverage
    BLOCKED           the host refuses this environment
    NO_SIGNAL         reachable, nothing resembling tax data

It never downloads the candidate files (a HEAD gives size and type), never
follows a paywall or a login, and treats a 403 as a full stop for that host —
the same rule people follow here. **It also gets things wrong, which is why it
only produces leads**: on its first run it classified three counties SALE_ONLY
because their *constable's office* was reachable from the home page, and
fingerprinted Parker as Tyler from a jury-management portal. Both patterns are
now narrowed; the general lesson is that the probe ranks a queue and a person
reads the page.

Its worst failure was not a false positive but a silent false negative, and it
took 91 probed counties to see it. Thirty-six of them landed in the review
queue saying *the tax office's own section was never reached*, which read like
a statement about small-county websites and was a statement about the probe:

* **The follow pattern did not match "Tax Assessor-Collector".** It required
  the literal phrases "tax office" or "property tax", so the most important
  link on every Texas county home page — and the office's name in statute —
  was never followed, while "Open Records Request" and "Annual Financial
  Reports" both were. Tyler read eight pages of its finance menu and zero
  about property tax.
* **The crawl was depth-first in reverse page order.** Followed links went to
  the front of the queue as they were parsed, so the last link on a home page
  was read first and the probe burrowed into whatever that was. Hood spent its
  budget on open records and marriage licences. Links are now **scored** — 3
  if the link might BE the data, 2 for the office that holds it, 1 for
  everything else — and the best unread link is always next.
* **The appraisal district could only contribute its home page.** One host was
  "ours", so links found on the CAD — the fallback that exists *because* a
  small county's tax office often lives there — were classed as external.

Measured on counties that had failed: Leon 1 → 12 pages read, Midland 1 → 13
(and DISCOVERY_HIGH, 35 candidate files), Kerr 1 → 7, San Jacinto 0 → 5,
Hood 0 → 2 tax pages. Across the re-run sweep the share of counties reaching
at least one page about property tax went from **46% to 87%**.

Every lead the old probe produced without reaching a tax page was **deleted**
rather than kept. A lead from a probe that could not find the tax office says
nothing about the county, and leaving it in place would have bought coverage
with rows that do not mean anything — which is the one thing the 254-county
milestone is not allowed to do.

The leads file itself had a matching bug: `save()` dumped the calling
process's whole dictionary, making it last-writer-wins, and two sweeps running
at once took the count *backwards* from 111 probed counties to 89. It now
re-reads, unions and renames a pid-unique temp file into place.

**`filekind.py` — what a published file IS, from what the county calls it.**
The repaired sweep collected 1,338 candidate files across 127 counties and put
every one of those counties in the "a person must read these" queue. Most of
what it found is an appraisal district's **value roll** — titled by the
district itself as a certified appraisal roll — and an appraisal roll says what
property is worth, never what is owed and unpaid. Rediscovering that 127 times
by hand is the work this layer removes.

It is deliberately asymmetric. **DELINQUENT wins over every other kind**: a
file naming delinquency is the one thing that must never be explained away, and
a delinquency signal counts wherever it appears, path included. Everything that
*dismisses* a file reads only the file's own name and the county's own link
text, so a directory can never dismiss a file. Anything it cannot place comes
back `UNKNOWN` and its county stays in the queue. Calling an appraisal roll
"not delinquency" is safe because the district titled it; calling an
unrecognised file "not delinquency" would be a guess.

Two defects in it changed county outcomes before they were found, both by
checking the output against the counties' own pages:

* Vendor download endpoints put the real filename in a query parameter and a
  verb in the path — `/Forms/ZipFileDownload?fileName=2026+Certified+Values
  .zip`. Matching the whole URL let `/Forms/` satisfy the administrative
  pattern's "form", so files it genuinely could not place came back as
  administrative material and **closed their counties**.
* Those names arrive URL-encoded, so every word boundary is a `+` that no
  pattern matches, and a plainly titled "2025 Certified Appraisal Roll" was
  unplaceable unless the link text happened to repeat it.

A levy or tax roll is the **collector's** product and was sitting in the
pattern that dismisses a county. It now sits with the collection-transfer
exports, which never close a county — they open one.

Three more, all from the same mistake in different clothes: **a name is not a
description.**

* An **officer's title** is not a description of a file. Lipscomb's twenty-two
  truth-in-taxation rate worksheets sit under a page banner ending "…OUR COUNTY
  TAX ASSESSOR-COLLECTOR BY MAIL OR EMAILED", and that one word placed all
  twenty-two as collector products, holding the county in the review queue on
  the strength of a mailing address. The collector's *product* still matches —
  Midland's `2023-COLLECTOR-FILE.zip` has no "assessor" in front of it — and so
  does "collector information", which is a phone number, not a file.
* A **taxing unit's name** is not a description either. "2023 Tax Rate
  Calculation Worksheet - Farm Market Road" read as a road layer. A label
  shaped `<what it is> - <whose it is>` describes on the left and names on the
  right, so the description is read on its own first; a head that says nothing
  hands back to the whole label, and DELINQUENT is settled before any of it.
* `form` was matching inside "INFORMATION", which dismissed Loving's and
  Wilbarger's taxing-unit code table for the wrong reason. It is now dismissed
  for being a taxing-unit code table.

**The foreclosure tail has its own kind.** A tax-sale notice, sheriff's or
constable's sale list, resale notice or struck-off inventory **is** delinquency
— it is the small end of it that reached judgment and sale — and it is never
countywide coverage. Calling it DELINQUENT would promise a roll it is not;
letting it fall through dismisses it wrongly, which is what was happening:
San Saba's six sale notices read as appraisal material off "Notice_of_Sale"
matching "notices", and Morris' sale list could not be placed at all. `SALE`
sits directly below DELINQUENT, and a county whose only delinquency material is
a sale notice resolves to `sale_list_only` — researched, with the evidence
naming the list and saying why it is not coverage.

**`relabel.py` — recover the county's own words, never invent them.** The
sweep scraped most hrefs out of page source and recorded them with the
placeholder "(from page source, not a rendered link)", so all that survived was
a filename. `2025-Gaines-Real-Certified.zip` cannot be placed from its name;
the sentence Gaines wrote beside it — *2025 Certified Appraisal Roll – Real
Property Data Export Files* — places it instantly. This re-reads only pages
already in a county's `fetched` list, parses them with an HTML parser rather
than a regex, and attaches each link's real anchor text. An anchor holding only
an image yields nothing, and that file stays unplaceable.

**`acthunt.py` — ask for what nobody links.** Dallas, Angelina and Ector
publish the same 534-byte ACT product from three unrelated directories under
three unrelated names:

    Dallas    /Assets/uploads/docs/tax/trw/trwfile.752039.zip
    Angelina  /files/pdf/tax/Delinquent/trwfile.110125.zip
    Ector     /downloads/ubf/UNPAID_BALANCE_FILE_2026-08-20-8202026.ZIP

Eighteen of the twenty-four ACT counties came back "nothing published" from a
link crawl, which is **not the same finding**. So this asks for landing pages
by name, in the small stable vocabulary counties use for bulk data, and for
directories by name, taken from those three observed publishers — many county
servers still return an index listing, which names every file in the directory
including the ones no page links.

It is not a scanner: the path list is short, fixed, derived from real
publishers, guesses no filenames, and is requested once per host at the normal
two-second throttle. A 401, 403 or login page is recorded and left alone. A hit
is a lead and never a status. A clean miss is worth recording too — *these
paths were requested on both official hosts and all of them returned 404* is a
far stronger basis for a records request than *no page linked a file*.

Validated against the counties whose answers are already held. On Ector it
found the published unpaid-balance file plus **four more unpaid-balance files
the statewide sweep never saw**, in a directory no page links. That same
validation caught a silent no-op: Dallas and Angelina were researched before
the sweep and are not in the leads file, so the hunter had no host to ask and
reported *0 paths requested, 0 files found* — for the two counties whose files
are in our hands. It now raises `NoHosts` and falls back to the official URLs
the registry already holds.

**`vendors.py` + `vendors.yaml` — the compounding bet.** Cameron's real value
was never one county: its file is a vendor product, and the repeating-block
support written for it is a property of the product. The registry records each
family at the level of proof it has actually earned:

    verified_on             a county's real bytes were parsed and passed QA
    document_confirmed_for  the county's own layout document was read
    assumed_for             only the fingerprint matched; nothing was read

A county in `assumed_for` gets no ingestion config and no status promotion.
`adapter_template` is a skeleton of the OPTIONS a family needs, never offsets —
the validator refuses a template on a family with no verified county, because
pointing Cameron's offsets at another EZ-TAX county and watching the parse
"succeed" is how you publish somebody's neighbour's debt.

## Conversion: eight CONFIRMED_DOWNLOAD counties, five converted

A county whose file is *reachable* is not a county the product can answer for.
The eight counties standing at CONFIRMED_DOWNLOAD were each taken as far as
their own evidence allowed, which turned out to be five counties into running
ingestion and three counties into a documented refusal.

| County | Parcels | Vendor family | Reused or new | Match rate | Reconciliation |
|---|---:|---|---|---:|---|
| Ector | 75,704 | `act_trw` | **reused** (Angelina's) | **95.70%** | not attempted |
| Bell | 165,576 | `pacs_condensed_delinquent` | new family | **82.89%** | none published |
| Midland | 72,126 | `export_dlqatty` | new family | **92.19%** | levy = value × rate, 34,769 / 36,010 units (96.6%) |
| Taylor | 67,751 | `true_automation_collections` | new family | **90.03%** | EXACT, 447 / 447 groups, all five figures |
| Sabine | 15,915 | `export_dlqatty` | **reused** (Midland's) | **79.14%** | levy = value × rate, 52,415 rows |

**Not one of them needed a new parser.** Every one is an `ingestion:` block
over an adapter that already existed — `fixed_width` for Ector and Taylor,
`excel` for Bell and Sabine, `csv` for Midland — which is the whole point of
the adapter set. Two of the five needed no new family either: **Ector is
Angelina's `act_trw` product** and **Sabine is Midland's `export_dlqatty`**,
both converted by writing a config against a family that was already there.
Sabine is the cleanest demonstration — a fifth of Midland's size, same
product, same afternoon.

Four families were added to `vendors.yaml`, taking it from 11 to 15. One of
them,
`true_automation_fixed_export`, is recorded with
`is_a_delinquency_source: None` — it is a *shape* that a county may publish as
delinquency or as a current roll, and the family is not allowed to answer that
question for the county.

### The three that were not converted, and why

These are the interesting ones, because each could have been made to "pass".

**Williamson** parses cleanly, matches 78.4% of ACRE's parcels, and reconciles
against the county's own control totals on both entity count (129 / 129) and
record count. It is not ingesting because **the county never uses the word
delinquent** — not on the file, not in the link text, not on the page. Reading
a roll that does not claim to be delinquency as delinquency is exactly the
reinterpretation the rules forbid, and a 78% match rate is not a reason to do
it. The file, the layout and the reconciliation are all recorded, so the day
the county labels it the conversion is an afternoon.

**Denton** confirmed a vendor family on a second county — Collin's
`ar_receivable` config parses Denton's `AR090826.DAT` unchanged — and for two
batches could not be ingested, because no published file seemed to reach
ACRE's StratMap-style `apn`: the legal-description bridge covered 16.0% and a
first read of the master's "Appraisal District Number" matched 2.5%. The 2.5%
was a reading error, not the county's: the master is line-based (950
characters + CRLF) and one 953-byte line in 639,463 shifts a fixed-width read
by a byte for every record after it. Read by line, the field IS the Denton CAD
geo id ACRE carries as the apn — cut to 25 characters on most records. The
rule that completes a cut key (`crosswalk.build_denton`) is measured, held-out
tested on every build, and labelled per key: a key the county wrote in full is
EXACT, a completed key HIGH. 335,612 accounts reach 332,560 parcels (94.97% of
the county); 22,124 of 29,616 real Denton receivable rows attach (74.7%), and
the 193,948 rows on personal, mineral, mobile-home and other-district accounts
are excluded before matching and counted. **The unmatched identifiers were the
finding** until the field was read correctly; forcing them would have produced
a high-looking rate over parcels that are not those parcels, and the 7,492
rows the rule still abstains on stay unmatched for the same reason.

**Kendall** has no bridge to build: the district publishes no appraisal export,
and the collector's `prop_id` reaches 2 of 890 ACRE parcels.

### What it moved

Parcel-weighted coverage is the measurement that matters, and it moved by the
exact sum of the five counties: **2,381,461 → 2,778,533 ACRE parcels with a
delinquency source ingesting (19.65% → 22.92%)**, +397,072. Counties ingesting
went 6 → 11. The machine-readable figure did not move at all
(3,439,838 parcels, 28.38%) — and that is correct: these counties were already
machine-readable, and what changed is that the machine now reads them. Quoting
the machine-readable number as the coverage number is the mistake the two-part
milestone exists to prevent.

## Availability is not usefulness

`research_status` answers *can we get at this county's data*. It says nothing
about whether the data, once got, means what a reader will assume. Cameron and
Dallas are both CONFIRMED_AUTOMATED and they are not equally certain — Cameron
reconciles against a figure the county itself publishes and joins 99.4% of
ACRE's parcels; Dallas has no published aggregate to check $538 million
against and joins 71.53%. So every county carries a second block, and every
dimension in it may be UNKNOWN independently:

    access_status             BULK_DOWNLOAD / API / PORTAL / RECORDS_REQUEST / BLOCKED / NONE_FOUND
    automation_status         AUTOMATED / BUILDABLE / NOT_BUILT / NOT_POSSIBLE
    semantic_confidence       HIGH / MEDIUM / LOW
    parcel_match_rate         measured by a run, never estimated
    financial_reconciliation  PASSED / PARTIAL / FAILED / NO_AGGREGATE_PUBLISHED / NOT_ATTEMPTED
    current_year_policy       SOURCE_IS_DELINQUENT_ONLY / INCLUDED_COUNTY_ASSERTS / EXCLUDED_NOT_ASSERTED
    tax_suit_confidence       CONFIRMED / POSSIBLE / NONE_IN_SOURCE

Two of those are enforced rather than advisory. A `parcel_match_rate` without
an AUTOMATED pipeline is rejected, because a match rate is a measurement. And
**semantic_confidence HIGH with current_year_policy UNKNOWN is rejected** —
Cameron's lesson, made structural: not knowing how a source treats the current
tax year is a hole big enough to swallow a year of debt in either direction,
however clean the parse.

`NO_AGGREGATE_PUBLISHED` deserves its own name for the same reason. It is not
a pass. It means there was nothing to check against.

## Semantic quarantine

The vocabulary exists so that a row the source cannot characterise is never
rounded toward debt, and so that a row it CAN characterise is not thrown away
either:

    UNKNOWN              the source cannot say
    PAID                 the source states this year is settled
    NO_DELINQUENCY_FOUND source covers the county; this parcel is not on the roll
    CURRENT_BALANCE      money owed on a year the county has NOT called delinquent
    DEFERRED             Tax Code 33.06/33.065 — collection suspended by law
    DELINQUENT
    DELINQUENT_TAX_SUIT / _FORECLOSURE / _TAX_SALE

Cameron carries 222,900 current-year LINES — 202,014 settled and 20,886 owing
— which expand through the repeating blocks into 1,214,741 records. Under the
old vocabulary every one of those records collapsed to UNKNOWN, throwing away
a fact the county does publish; they are now **1,125,477 PAID and 89,264
CURRENT_BALANCE**, and Cameron's UNKNOWN count is zero: every row in the file
is characterised. (Lines and records are different units and the fixture pins
both, which is the whole reason `input_lines` and `parsed_records` are
separate figures.) **CURRENT_BALANCE is not
a softer DELINQUENT** — it is the single most dangerous status in the file,
because rounding it up is exactly the error this layer refuses. So only
DEFERRED and worse (`schema.REACHES_PARCEL`) ever reach a `ParcelDelinquency`;
the rest stay at record level where provenance can show them. Cameron's parcel
file is 11,272 entries either way. What changed is honesty, not output.

Litigation gets the same treatment as a separate axis, because *is there a
cause number* and *is there a suit* are different questions:

    TAX_SUIT_CONFIRMED   the source states litigation (Dallas's SUIT column, A/J/L)
    TAX_SUIT_POSSIBLE    a cause number and nothing else (Cameron, 34,353 records)
    NO_TAX_SUIT_EVIDENCE
    UNKNOWN

A POSSIBLE never produces DELINQUENT_TAX_SUIT. A county declares
`suit_evidence: possible` when that is all its file supports, and the evidence
is kept instead of discarded.

### When the county's own sentinel outranks the rule

A delinquency rule reads a file's structure. It cannot read a footnote. Travis
publishes an open-data CSV of 8,258 accounts, every one carrying a positive
`Delinquent Total`, and `positive_delinquent_total` therefore called every one
of them delinquent. But 4,606 of those rows — $27,359,447.75, median
$2,439.93, max $1,658,028.55 — set `1st Year Delinquent` to `0000` or blank,
and Travis's own layout says what that means:

> A blank or 0 indicates either the amount due is fees only (no taxes) or that
> the account was paid off in the previous 24 hours.

Fees-only is not delinquent tax. Paid off is not delinquent at all. They are
opposite readings, the file does not distinguish them, and so **neither is
available to us**. `undetermined_when` lets a county declare the field and the
values its own documentation calls undetermined; a matching row is UNKNOWN
whatever the rule concluded, and never reaches a parcel. It requires a
`because` carrying the county's own words, because suppressing a delinquency
claim is a decision and a decision with no citation is indistinguishable from
a bug.

Travis parcels carrying a delinquency claim: **3,295**. The 3,652 rows that
name a real earliest delinquent year ($54,054,788.13) are the part of that
file that supports the word. This is why Travis is a county with an automated
source AND an open question in the records queue.

`check_config` also enforces `DELINQUENT_RULES`, which existed as a list that
nothing checked. A mistyped rule name fell through every branch and produced a
run with zero delinquent records and no error — the quietest possible way to
publish nothing while looking like it worked. A config with NO rule stays
legal: that is how a county whose semantics nobody has established parses to
UNKNOWN, and requiring one would push a researcher to assert a rule they do
not have.

## Golden fixtures

`regress.py` re-folds a stored snapshot and compares every headline figure
against a number a human checked once — `data/tax_delinquency/expected.yaml`.
Two counties, chosen because they fail in opposite ways: **Dallas** is the
scale-and-history test (5.2M rows, 52 tax years, a 71.53% match rate that must
not quietly drift), **Cameron** the semantics test (repeating blocks,
levy-minus-payment money, a current year held out, a 99.4% join).

The snapshots are gitignored — they carry owner names — so on a machine
without them this reports SKIPPED, loudly, and never as a pass. `--require`
turns a skip into a failure on a runner that is supposed to hold the data.

The harness folds a file line by line, which is right for Dallas's and
Cameron's fixed-width streams and wrong for a CSV. Pointed at Travis it
rejected all 8,259 lines and wrote a fixture claiming zero records and zero
parcels — a golden file pinning the harness's own failure, which would have
passed for ever after. It now **refuses** a `stream: false` county rather than
guess, and counts that as a skip, which `--require` still turns into a
failure. A fixture that pins a bug is worse than no fixture.

## The roll is not discretionary

    Sec. 33.03. DELINQUENT TAX ROLL. (a) Each year the collector for each
    taxing unit shall prepare a current and a cumulative delinquent tax roll
    for the taxing unit.

    (b) The collector for a taxing unit shall indicate on each delinquent tax
    roll for the taxing unit that a delinquent tax included on the roll is
    deferred or abated under Section 33.06 or 33.065, if applicable.

Texas Tax Code, read from the Legislature's own text on 2026-09-11
(`tcss.legis.texas.gov/resources/TX/htm/TX.33.htm`). Subsection (b) was added
by S.B. 539 of the 88th Legislature and takes effect for 1 January 2024.

**This changes what a records request is.** Every county now sitting at
RECORDS_REQUEST_REQUIRED is not a county where we are asking whether such a
record exists. It is a county where the roll exists by statutory duty, is
prepared every year, for every taxing unit the office collects for, and is
simply not published. "We have no such record" is not an available answer, and
the request letter now says so in the statute's own words.

Subsection (b) matters separately. The deferral it requires the roll to
indicate is the elderly / disabled / disabled-veteran homestead deferral under
33.06 and the appreciating-homestead deferral under 33.065 — exactly the
distinction this project keeps between DELINQUENT and DEFERRED, and exactly
what ACT's `DEFERRAL 'D'` and True Automation's `deferral_begin`/`deferral_end`
encode. A roll for 2024 or later should carry that flag; where one does not,
that is a question to ask the office rather than an absence to assume.

What it does NOT do is make a county's data public in a usable form, and it
does not turn a records request into a download. It raises the floor under the
ask; the file still has to arrive.

## Records requests: three queues

    READY_TO_SEND        established from the county's own pages that no usable
                         public bulk source exists; the letter is written
    NEEDS_MORE_RESEARCH  a plausible route is not exhausted
    DO_NOT_REQUEST_YET   we have NOT established the records are unpublished —
                         every BLOCKED county is here

That last one is the point. A county whose site refuses this environment is
our network problem, not theirs, and asking a public servant for records they
may already publish spends their time on it. The tracker carries
`fee_estimate` (read out of the county's own words — Ellis $40.00, El Paso
$73.20), `date_sent`, `response_due_date` (ten business days, a reminder and
not a legal deadline), `response_received`, `responsive_records` and
`appeal_needed`. Nothing here sends anything.

## Validation: suspicious data is not published

`validate.py` refuses a run rather than thinning it. FAIL stops publication and
**leaves the previous snapshot's parcel file exactly as it was**:

- zero records, or no money column mapped, or no tax year anywhere
- reject rate over 10% — the parser is reading the wrong file
- no record establishable as delinquent
- match rate under 50% — the identifier does not line up
- record count collapsed to under 40% of the last run
- total balance moved by a factor of 10 against the last run
- owner identity reached a parcel summary

A fetch whose bytes disagree with the shape the registry declares fails before
a parser sees it — an HTML challenge page saved as `delinquent.csv` is the most
common way a pipeline like this starts publishing nonsense.

## Raw data

Every fetch lands in an immutable dated snapshot under
`cad_local/raw/tax_delinquency/{fips}/{YYYY-MM-DD}/`, inside the tree git is
told to ignore, because a delinquent roll carries owner names. Snapshots are
never overwritten — comparing them over time is the only way to see a parcel
cure its delinquency — but identical bytes on the same day reuse the existing
file rather than duplicating 276 MB.

A failed run never deletes good data: the ledger records
`latest_attempt_status=failed` beside `latest_successful_source_date`, and the
product goes on showing the older data with its own date attached.

## Large counties

`stream.py` folds a file into per-parcel aggregates without holding it.
Dallas's 5,247,132 rows over 2.8 GB would be several gigabytes as record
objects; the aggregation is associative, so it folds, and the accumulator is
bounded by the county's *delinquent* parcel count (30,221) rather than the
file's length. The zip is never extracted.

## Reaching the parcel

A county artifact is not a result a customer can see. Three things must
happen after `cli.py update` writes `cad_local/<County>.delinquency.json`, and
each is a separate command with a separate failure:

1. **The delinquency pass stamps the county file.**
   `platform/bulk/delinquency_bulk.py --county Williamson` (or `--all`; it is
   also the last pass in `intake_chain.ORDER`, after `taxroll`). It reads the
   artifact's *publishable* layer only — `ParcelDelinquency`, never a record —
   and writes twelve `parcel.tax_*` fields. A parcel is stamped
   `parcel.tax_delinquent: True` only under an adverse status; the field is
   **never written False**. A parcel the collector's file does not name gets
   `parcel.tax_delinquency_checked` alone — *which file was looked at, and
   when* — and only where the source can reach it: in a `crosswalk_only`
   county, parcels outside the crosswalk are left untouched rather than
   marked checked, because the file was never able to name them. Nothing an
   owner is identified by leaves the artifact.

2. **The site line says what a checked, unnamed parcel means.**
   `sitelines.delinquency_clause` reads *no delinquent record on <file> — a
   parcel absent from a collector's file may be paid, or billed by a collector
   that file does not cover; this is not a statement that taxes are current*.
   A named parcel reads its status, the years, the base due, deferral, and any
   suit evidence. The clause is appended to the existing `tax` line, so every
   consumer of that line (site page, memo, exports) carries it.

3. **The index is rebuilt** — `build_index.py --stale` — because a search
   answers from the parquet, not the county file. The launch gate's
   *the tax collectors' files have reached the index customers search* check
   is CRITICAL: a county file older than its artifact, or an index older than
   its county file, means the product is asserting something the collector's
   own file no longer says.

## The tax-sale list: a partial signal, kept apart

The taxing units' delinquent-tax counsel — Linebarger Goggan Blair & Sampson,
in a large share of Texas counties — publishes at taxsales.lgbs.com the
properties it has in the foreclosure process: scheduled for a tax sale or a
resale, struck off to the taxing units at a sale that drew no bidder, or
listed for a future sale. Every listing carries the collector's account
number, the suit's cause number and a point. `salelist.py`
(`cli.py sales`) reads the statewide list through its public API, one page
at a time under the same throttle and retained-snapshot rules as any fetch
(`cad_local/raw/tax_delinquency/lgbs/<date>/`), and treats it as exactly
what it is:

- **It is the tail of delinquency, never the roll.** A parcel can owe for
  years without reaching a suit; most never do. So a county the list names
  is counted on its own line (`registry.SALE_STAGE`, printed under the seven
  by `cli.py status` and on the coverage page) and in **none** of the seven:
  not ingested, not linked, not available. Its parcels are never stamped
  `parcel.tax_delinquency_checked`; absence from a sale list means nothing.
- **What a listing establishes**, in the source's own words (its FAQ):
  scheduled SALE/RESALE and STRUCK OFF ("struck off to the taxing
  jurisdictions in trust … may be purchased for the minimum bid") are
  `DELINQUENT_TAX_SALE`; FUTURE SALE ("have not been scheduled for sale, may
  be set for sale in the future") is `DELINQUENT_TAX_SUIT`. The suit is
  `TAX_SUIT_CONFIRMED` on every listing, because the firm that filed it
  publishes the list and names the cause. Cancelled and Sold listings are
  excluded, counted, and establish nothing.
- **It carries no money and no tax year.** The FAQ calls the posted minimum
  bid an estimate of the judgment plus costs; the "value" is not a balance.
  Neither reaches a parcel. The gate is told so (`check_run(...,
  require_year=False, require_money=False, kind="sale_list")`) and runs every
  other check unchanged.
- **A match is made on an identifier, and the basis is written down.** In
  order of strength: the county's crosswalk, a measured account rule in
  `normalize.py`, the registry's research statement of the collector's
  account, or verbatim equality of the listing's account and ACRE's apn; the
  QA report carries `identifier_basis`. Where the list writes the appraisal
  district's PACS prop_id and ACRE's apn is the district's geo_id, the
  district's own certified roll export prints both in one row, and
  `crosswalk.py --from-taxroll <County>` builds an EXACT crosswalk from it
  (`cad_local/crosswalks/<County>.json`, `defines_roll_reach: false` so it
  never narrows a roll's "checked" stamps). On 2026-09-14 that resolved
  Angelina, Atascosa, Bee, Caldwell, Camp, Kaufman, San Patricio and Shelby
  for Linebarger's list (217 parcels, every match corroborated by proximity)
  and Midland, Bandera, Hill, Newton and Brown for MVBA's. Levels 1 and 2 are the only matches
  (the record carries no address). Under the verbatim basis nothing but the
  listings themselves establishes the namespace, so at least five
  proximity-corroborated matches are required before the county publishes.
  The crosswalk maps EVERY spelling the district's identifier has, because
  the lists do not agree on one: the prop_id as printed, zero-stripped and
  R-prefixed (Houston and Wood write R12659; Navarro R09281); the geo id as
  printed, dashless (Jim Hogg), dashless and zero-stripped (Leon), dotted
  (Navarro's StratMap form); and, where the apn is itself the geo id
  (Franklin, Goliad, Marion, Wood, Lampasas), the apn's own other spellings.
  A four-group geo id also answers to its three-group short form
  (DeWitt's and Franklin's lists write 32500-00003-00020 for
  32500-00003-00020-000000) — but only where the dropped group is all
  zeros and no sibling parcel shares the prefix: a child with a non-zero
  suffix registers the same short form as a blocker, so the prefix attaches
  to nothing rather than to the parent by default (`crosswalk.geo_short_form`,
  the rule Denton's master roll is read by). On the listing's side a number
  is looked up as printed and without its leading zeros (`match.account_forms`),
  and two spellings naming different parcels is no answer. The certified-roll
  importer keeps the export's geo id beside the prop_id (`geo_id`) so the
  crosswalk can say both. On 2026-09-15 that published Aransas, DeWitt,
  Franklin, Goliad, Gonzales, Houston, Leon, Morris, Navarro, Pecos, Rusk,
  San Augustine and Wood for Linebarger's list and Freestone and Lampasas
  for MVBA's; Jim Hogg (2 of 7 beyond 2 km), Marion (a third of the parcels
  its padded number reaches lie beyond 2 km — it is not shown to be the
  prop_id) and Panola (the one parcel is not in ACRE's county file) stay out,
  with the reason in each QA file and the registry note.
- **Every match is corroborated by proximity, never made by it.** A match
  whose parcel centroid lies more than 2,000 m from the listing's geocoded
  point is detached as a probable coincidence of digits, and a county whose
  matches mostly fail that test is not published — its identifier is not the
  apn. Within 2 km corroborates the match; it does not place the point on the
  parcel (the site's own terms call its geocoding "not reliable"), which is
  why the point only ever *removes* a match made on the identifier and can
  never attach one: a wrong point detaches a true match, the safe direction.
  Where twenty or more corroborated matches say a low match rate is ACRE's
  coverage rather than a wrong identifier, the roll's 50% floor becomes a
  warning: Harris attaches 184 of 386 listings under its registry-stated
  HCAD account, 182 within 2 km of their parcel's centroid; the other 200 are
  accounts the ACRE index does not carry. Tarrant's listings carry the
  district's form of the account and reach the crosswalk through the
  eleven-digit zero-fill rule in `normalize.py`.
- **The statewide read is verified before anything is believed.** The API is
  read page by page; the read is accepted only when the last page has no
  next page, the rows equal the total the API reports, offsets are
  contiguous, no page repeats, no page before the last is empty, and every
  listing id is unique. A manifest is written beside the pages either way.
  An incomplete or malformed read publishes nothing, withdraws nothing and
  refreshes no date: the last complete snapshot stands with its own dates,
  the ledger records the failed attempt, and `cli.py status` and the
  coverage page say so. `--from-manifest` replays a snapshot with the
  original read's date as the evidence date and the replay recorded
  separately; a replay never withdraws a county, and a county leaves the
  signal only on a fresh, complete read that no longer names it.
- **Its own files.** `cad_local/<County>.delinquency.sales.json` and
  `reports/tax_delinquency/<fips>_sales_qa.json`, never the roll's. The
  stamping pass merges each publisher's list knowing whose it is (its
  `SALE_KINDS`: sales, mvba, pbfcm): the status becomes
  the worse of the roll's standing and the listing's, the roll's money and
  years stand, and `parcel.tax_sale_stage` / `parcel.tax_sale_asof` carry
  the listing's stage and provenance. A parcel only the list names gets the
  listing's standing with the list as its as-of. When the list stops naming a
  county, its artifact is rewritten empty so the stamps clear. A second
  publisher's list (below) is written under its own kind
  (`.delinquency.mvba.json`, `_mvba_qa.json`); a parcel on both keeps both
  reads in `parcel.tax_sale_asof` and each distinct stage once.

### A second publisher: MVBA's monthly bid sheets and in-trust lists

McCreary, Veselka, Bragg & Allen (MVBA) posts at mvbalaw.com/tax-sales/ one
PDF bid sheet per county it sells in person each month, under a heading that
names the sale date, and one in-trust list per county holding land struck
off at earlier sales. `mvba.py` (`cli.py sales --provider mvba`) reads both
pages, fetches every county PDF ten seconds apart (the site's stated
Crawl-delay), converts each with `pdftotext -layout`, and runs the same
county pipeline and gate as Linebarger's list through `salelist.run_county`
with a `Provider` naming the firm and the artifact kind. What differs:

- **What is taken from a sheet.** The tract number, the suit number, the
  account number(s), the judgment's last tax year and the sale date. The
  style (the defendant), the legal description and the address are read
  past and never written anywhere but the retained PDF. **The minimum bid is
  never a balance**: the sheet says it is the judgment plus costs and "may
  not include tax years subsequent to the judgment year"; no money field is
  set from it, and the judgment year is counted in the QA report, not
  written as a tax year.
- **What a listing establishes.** A tract on a bid sheet is
  `DELINQUENT_TAX_SALE`, suit `CONFIRMED`, stage *scheduled for tax sale on
  <date>*; a tract marked "Bid in Trust <date>" is a resale of county-held
  land and says so with both dates; a row on an in-trust list is *struck off
  … held in trust; available for resale* with the struck-off date where the
  list states one. Rows whose suit column says Gift or N/A are excluded: the
  county holds them, but not from a tax sale.
- **Removal is not resolution.** Next month's sheet is a new sale; a county
  that leaves the pages is withdrawn with the reason *the pages do not say
  whether the tracts sold, were redeemed, cancelled, postponed or paid*, and
  nothing is ever written as paid.
- **The read is verified.** Both pages must fetch; every linked county PDF
  must fetch, convert and parse; tracts must run 1..N without a gap with an
  account on every tract; the sale date must be read from the sheet and agree
  with the page. A county whose document fails is NOT ACCEPTED — nothing
  published or withdrawn for it, the failure on the manifest under
  `cad_local/raw/tax_delinquency/mvba/<date>/` — and withdrawal needs both
  pages complete on a fresh read. A replay keeps the original read's date.
- **No point, so the crosswalk is the basis.** The sheets carry no
  coordinates, so proximity cannot corroborate a verbatim match; every county
  measured writes the district's prop_id (Hill 58 of 58, Bandera 10 of 10,
  Brown 24 of 24, Midland 17 of 19 named in the district's export), and the
  taxroll crosswalk above is what attaches them. Lampasas's sheet pads the
  prop_id to twelve digits and attaches 5 of 8 through the zero-stripped
  lookup. Freestone's sheet writes the prop_id followed by a six-digit
  sequence (46729000001): the registry records that as a measured rule
  (`sale_list.mvba_account_form`, 23 of 23 prefixes on the certified roll
  when six digits are cut, 5 of 23 at five and 11 of 23 at seven),
  `mvba.records_for` reads the prop_id out under it, and the match is HIGH
  under `account_rule` — a rule, not a county statement, so never EXACT.
  Nothing is cut without that registry statement. Mason and Runnels have no
  export on hand and no basis; the gate refuses them and their QA files say why.
- **The tax line says it in the list's terms**: *delinquent property taxes —
  scheduled for tax sale on 2026-10-06 (Linebarger … tax-sale list … read
  2026-09-14)*, or *… a tax suit is on the account; in the delinquent-tax
  counsel's inventory for a future tax sale; no sale date set*.

The first statewide read named 4,144 Texas properties across 96 counties;
39 counties published, 2,627 parcels named. Where the list's bare digits are
the apn's own without its dashes or leading zeros — Galveston (165 of 173),
Liberty, Val Verde, Cass, Victoria, Jasper — a measured rule in
`normalize.py` joins them and proximity corroborates the matches. The counties it still
cannot reach are those whose collector's account is not ACRE's apn in any
spelling and has no crosswalk (Navarro's five digits against a dotted map
key, Montgomery's thirteen against a dashed eleven, San Patricio's five
against a dashed fifteen) — each a per-county identifier question, written
down in its QA file, not a threshold to lower.

### A third publisher, read under measured rules: Perdue Brandon (PBFCM)

Perdue, Brandon, Fielder, Collins & Mott posts at pbfcm.com/taxsale.html one
PDF per county sale, named `docs/taxdocs/sales/MM-YYYY<county>taxsale.pdf`
(the Harris and Fort Bend sales are one PDF per constable precinct;
Kirbyville is Jasper County's sale, Whitney ISD is Hill County's). The page
keeps naming past sales whose files no longer answer, so `pbfcm.py` reads
only the files whose name carries this month or one of the next four, and
resolves the file name to the registry's county (a precinct suffix and a
handful of district and city names mapped by hand; a name no county
resolves is a page problem on the manifest).

Each office lays its sheet out differently, and the text a PDF yields is
the cells in reading order, not rows, so the sheet is read by ONE rule per
county recorded in the registry as `sale_list.pbfcm_account_form` — the
token pattern, how it reaches the parcel key, and the measurement that
established it — and a county without a measured rule is fetched, retained
and NOT ACCEPTED, with that reason on the manifest. Measured on the
October 2026 sheets (2026-09-16):

- Harris (six precinct sheets): the 13-digit HCAD account at the row's end,
  which is ACRE's own Harris apn; 38 distinct tokens, 21 of them in the
  Harris index (536,511 accounts held). A token not found is a parcel the
  index does not hold, never a guess.
- Hidalgo: the district geo id printed without its dashes; restored at the
  fifth, seventh, tenth and fourteenth characters, 8 of 8 are index apns,
  and the index's 327,151 apns give 327,151 distinct dashless keys.
- Brazoria: the Property ID column (9999-9999-999) is the apn as ACRE
  holds it; 16 of 16.
- Bandera: the six-digit Account column is the district prop_id, joined by
  the county's crosswalk (63,276 keys); 3 of 3 — and three tracts without a
  point are below the gate's floor, so Bandera reads clean and publishes
  nothing until a month's sheet is long enough to corroborate itself.

Every other county the page names in the window (Cass, Clay, Hill, Jasper,
Johnson, Mitchell, Smith, Waller, Wichita and the rest) has a sheet the
reader fetches and does not accept: their identifier forms are observed
(Cass a seven-digit account and a dashless geo id, Jasper five digits,
Johnson 999-9999-99999, Hill six digits, Mitchell a 99999-99999-99999-999999
geo id, Smith an 18-digit geo id inside the legal description, Waller an
R-number with the geo id in parentheses, Wichita a notice with no list) but
none is measured until the county's index exists — the intake chain is
still building those counties — and a rule is never written from a guess.

What a sheet establishes is what the other firms' sheets establish: a
tract scheduled for a tax sale on the sheet's date under a named suit,
DELINQUENT_TAX_SALE with the suit CONFIRMED, MEDIUM confidence, no point.
The tract's own cause number is not carried: the offices print it in a
column the extraction does not keep beside its account, and a suit number
attached to the wrong tract is worse than none. The style, the legal
description and the address are read past under the wall; the minimum bid
is never a balance; the adjudged value is the court's figure for the sale
and is not kept. The identifier basis the gate reads for this provider is
the measured rule itself (`identifier_basis(..., kind="pbfcm")`), so a
county with a rule passes on its match rate and a county without one never
reaches the gate.

    python3 platform/delinquency/cli.py sales --provider pbfcm [--county Harris] [--dry-run] [--from-manifest PATH]

Carried to the parcel. The stamping pass (`platform/bulk/delinquency_bulk.py`)
lists `pbfcm` among its `SALE_KINDS` since 2026-09-16, so a county's
`.delinquency.pbfcm.json` reaches `parcel.tax_sale_stage` / `_asof` beside
the other publishers' and the index after it. What the first real read
measured, so the numbers are not read as a rule defect:

- Harris: 38 distinct 13-digit tokens on the six October sheets, 21 held by
  the index. Of the 17 the index does not hold, 16 are real-property
  accounts in HCAD's own roll export (state classes A1/A2/A3, C1/C3, F1,
  Z4, 1D1; 1,601,940 accounts on hand) that ACRE's Harris parcel file
  (536,512 parcels) does not carry — the parcel layer's deficit, which the
  missing-data work tracks, not a mismatch of identifiers — and 1 (precinct
  3 sheet) is in neither the roll nor the file, so it is not a current HCAD
  account as printed. None is a personal-property or mobile-home account.
  (Found on 2026-12-28: the State files Harris in two shapefiles, and the parcel
  file was made from the first alone, 542,330 rows of 1,546,774. A pull made
  since then holds both.)
- Links the page carries that answer 404 are recorded, each with what was
  observed and what happens next, in
  `reports/tax_delinquency/pbfcm_links_unresolved_<date>.json` (23 on
  2026-09-16: 22 September sheets for a sale already held, one October
  Harris precinct not yet posted). A sale that has passed is not a current
  listing, so nothing is recovered for those; the archive probe answered
  429 that day and was not retried.
- The nine counties read without a rule on 2026-09-16 were measured against
  their parcel files the same day (their indexes follow the chain). Six
  now carry a rule: Waller (the geo id printed dashless in parentheses,
  6 of 6), Mitchell (the geo id broken over two lines and joined by a
  two-group rule, 11 of 12; the twelfth prints a short group and stays
  unmatched), Johnson (dashes where the district writes dots, joined with
  `join_with`, 4 of 4), Hill (the PACS prop_id through the district's own
  roll-export crosswalk, 29 of 29), Clay (the prop_id closing each money
  line, which is the county's own apn, 8 of 8, anchored after the two
  amounts because bare four-digit tokens include years that are also Clay
  apns) and Cass (a GEO- id printed for 2 of 5 tracts; the other three
  print only a prop_id nothing bridges). Three stay without a rule:
  Smith's sheet prints an eighteen-digit geo id the district's roll export
  does not carry (its accounts are R-numbers, which the sheet omits);
  Jasper's (Kirbyville) prints a five-digit prop_id with no roll export to
  bridge it; Wichita's file is a 2025 notice with no list. A rule's
  measurement is repeated against the index by the gate when the county
  is indexed, and a county the gate's floor turns away (Bandera, Cass) is
  read and not published.

## Commands

```bash
python3 platform/delinquency/cli.py status              # the coverage dashboard
python3 platform/delinquency/cli.py status --json       # machine-readable
python3 platform/delinquency/cli.py next --n 20         # what to research next
python3 platform/delinquency/cli.py validate-registry   # every way a row can be wrong
python3 platform/delinquency/cli.py coverage            # regenerate the tracker
python3 platform/delinquency/cli.py requests            # PIA templates (NOT SENT)
python3 platform/delinquency/cli.py update --county Dallas [--dry-run]
python3 platform/delinquency/cli.py update --all
python3 platform/bulk/delinquency_bulk.py --county Williamson [--dry-run]   # stamp the county file from the artifact
python3 platform/bulk/delinquency_bulk.py --all; python3 platform/bulk/build_index.py --stale   # ...then the index a search reads
python3 platform/delinquency/cli.py import --county Kerr   # adopt a records-request response
python3 platform/delinquency/cli.py sales [--county Dallas] [--dry-run]   # Linebarger's statewide tax-sale list, a partial signal per county
python3 platform/delinquency/cli.py sales --provider mvba [--county Hill]   # MVBA's monthly bid sheets and in-trust lists, the same signal under its own kind
python3 platform/delinquency/crosswalk.py --from-taxroll Hill Bandera       # EXACT prop_id -> apn crosswalk from the district's own roll export
```

## Adding a county whose file arrives by records request

1. Drop the file in `incoming/tax_delinquency/<County>/`.
2. `cli.py import --county <County>` copies it into an immutable snapshot.
3. Add an `ingestion:` block to that county's registry row describing the
   file's columns — adapter, field map, `delinquent_rule`, and
   `implied_decimals` if its amounts carry them.
4. `cli.py update --county <County>`.

No new pipeline is written. If the shape is not one the adapters know, that is
a reason to add an adapter, not to hand-roll a script.

## Limitations, stated

- ~~**Coverage is 4 of 254 counties.** Everything else is `NOT_RESEARCHED` and
  the product must say so rather than implying taxes are current.~~ All 254 are
  researched and none is `NOT_RESEARCHED`. The live limitation is the one below
  it: **11 counties are ingesting, covering 2,778,533 of ACRE's 12,122,481
  parcels (22.92%)**. For the other 77% the product must say it does not know,
  and must never let "no delinquent record found" be read as "taxes are
  current" — the distinction this whole layer is built around.
- ~~**Denton is blocked on an identifier crosswalk.**~~ Built and ingesting
  (2026-09-14). The county's full roll (`TaxRoll_V1_*.zip`, member `MM`)
  prints the Denton CAD geo id beside every account, cut to 25 characters on
  most records; `crosswalk.build_denton` completes a cut key with its zero
  final group only where the index holds exactly one parcel under that
  prefix, drops siblings as ambiguous, refuses to write if the held-out check
  on the full-length keys is wrong even once (9,523 tested, 0 wrong), and
  labels completed keys HIGH and full keys EXACT per key. The weekly fetch
  tells the delinquent archive from the full roll, both published under one
  name pattern and one date, by reading each tied link's first member name
  with a 4 KB ranged GET (`collect.first_member`; the county refuses HEAD).
  Reconciles to the county's AS summary on all 33 years and the ALL line.
- ~~**Tarrant is blocked on an identifier crosswalk.**~~ Built and ingesting.
  `Master.dat`'s map number, block and lot (1-based 169/177/182) reconstruct
  StratMap's parcel id: 641,476 accounts to 622,849 parcels, 90.29% of ACRE's
  Tarrant total, zero ambiguous. 13,716,250 records parsed with 0 rejected,
  3,180,959 delinquent, 15,393 parcels, $155,100,694.90 across tax years
  1939-2025. Its receivable sum reconciles to the county's own published total
  within 0.004%, the first county in the programme where that check is
  possible at all.
- **The tax-sale lists are a signal, not coverage.** Two publishers are read;
  the coverage page (`TEXAS_TAX_DELINQUENCY_COVERAGE.md`) carries the current
  count of counties and parcels per publisher and the counties whose
  collector's account is not ACRE's apn in any spelling and has no crosswalk;
  those stay unpublished with the identifier question written in their QA
  files. A parcel absent from a list is not thereby current, a minimum bid is
  never a balance, and no county is counted as ingested, checked or
  available because of a list.
- **Dallas's file URL rotates weekly** (`trwfile.<n>.zip`). The registry's
  `latest` block orders the landing page's links by that sequence number and
  `source_date_member` reads the county's own date from the archive member
  (`flat404.DALLASCOUNTY.<yyyymmdd>.<n>`); the number itself is never a date.
- **Penalty and interest are not separable in Dallas.** The file publishes a
  levy and a total; the difference is penalty, interest, court cost and
  abstract fee together, so `total_penalty_interest` is left null rather than
  filled with a subtraction the county does not publish.
- **The tax distress score is designed for, not implemented.** A score without
  transparent methodology is worse than no score.
- **Three CONFIRMED_PORTAL and six PARTIAL counties have an exact named
  blocker each, and none of them is solvable by more crawling.** Harris,
  Jefferson and McLennan expose delinquency one account at a time and publish
  no bulk route. Comal will sell the roll for $40 — no county fee is paid here.
  Kimble's format is already solved (it is Taylor's vendor product) and the
  newest export it publishes covers **2022**; re-checked 2026-09-12, nothing
  newer exists. Morris publishes its collector's roll as a CSV carrying every
  delinquency column, captured in **October, at billing** — 96.0% of the levy
  outstanding and `Delinquent_Start_Date` empty on all 58,655 rows — so the
  promotion action is the same file captured after 1 February, not a different
  source; re-checked 2026-09-12, still the October capture. Bexar, Fort Bend
  and Galveston run the ACT portal per account, and their appraisal districts
  publish appraisal rolls, which say what property is worth and never what is
  owed. Each of these is written in the registry as the specific thing that
  would promote it, so nobody re-derives it.
