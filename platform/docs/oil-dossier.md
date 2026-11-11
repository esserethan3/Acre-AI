# A reporting entity's dossier, and Martin County's five cases (2026-11-11)

The oil-and-gas roadmap Ethan supplied makes a well-and-acreage dossier the first product and Martin County the
first county. Its first stage ends when "Representative single-well, multi-well, inactive, horizontal and
transferred cases reconcile to source records without double counting." It says of the demonstration: "A strong
first demonstration would show a complete Martin County dossier with uncertain points clearly exposed."

`platform/etl/oildossier.py` assembles a dossier from the statewide layers: production by reporting entity
(`oil-production.md`), where it went (`oil-dispositions.md`), the operators by number (`oil-operators.md`), the
counties (`oil-counties.md`), EIA's prices (`oil-prices.md`), the well bores (`data/oil/wells/`) and the oilfield
lens around them. `platform/bulk/build_dossier_cases.py` chooses five Martin County entities by rule and holds each
to RRC's own rows a second time.

## The unit is the reporting entity

Texas reports oil by lease and gas by gas well. A dossier is of one reporting entity, keyed as the production store
keys it (`O-10-045664`: an oil lease, the dump's district number, RRC's lease number). Its production is never
divided among its wells, because no report divides it. A well bore that has also reported on another entity is named
with that entity, whose production stays its own.

`oildossier.for_wells(apis)` takes a tract's well bores and returns one dossier for each entity they report on, each
entity once however many of the wells are on it. That is the path from a tract to its production, and the roadmap's
first check, "A lease's production is counted once when portfolios or counties are totaled.", is the rule it keeps.

## Ten questions, each answered in statements

The sections are the roadmap's ten questions, in its order and its words:

1. What exactly is the asset or interest being evaluated?
2. Which wells, underground paths and documented units relate to it?
3. What production is actually reported, for which entity, through which month?
4. How does it compare with genuinely similar wells?
5. What do geology and completion evidence support, and what is missing?
6. Which rights and fractions are documented, and what title questions remain?
7. What water, disposal, power and transport options have evidence behind them?
8. Which permits, operating issues or closure obligations need investigation?
9. What cash-flow range follows from the disclosed ownership, price and cost assumptions?
10. Which three unanswered questions could most change the decision?

A section is a list of statements and a list of what is not known. A statement is a sentence, the kind of fact it
is, and the stores it opens to with the date each was read:

| basis | what it means |
|---|---|
| reported | as an operator or an agency filed or published it, and its source holds it |
| estimate | the source's own estimate, or a rough figure a store derives and labels as one |
| calculated | arithmetic here on reported figures, the arithmetic stated in the sentence |
| context | a published benchmark, or what the stores hold around the wells: not a fact about this entity |

A sentence labelled reported carries a figure a store derives only where the sentence says how: a landing formation
"by the formation tops filed for it and around it", a water figure "an estimate, not a measurement". What a
question asks that no store holds goes in the section's `unknown` list, in words. Nothing is guessed, and an unknown
is never filled in from a neighbour.

## What each section reads

- **1, the asset.** The entity's kind, number and RRC district; the county or counties RRC's county table puts its
  wells in, a split between counties said as RRC's estimate; the operator number on its reports, RRC's P-5 status
  for that number in RRC's words, and how many leases and gas wells that number reported on in twelve months; every
  operator number that has reported it, with the month each took over. The interest being evaluated, its size, the
  acreage and RRC's names for the lease and its operator are not known here, and the section says so.
- **2, the wells.** The well bores on file for it, by API number, from the production store's index, which joins
  the dump's completion table to the Full Wellbore file's filings; how many are horizontal, marked plugged or carry
  a shut-in date; any that also reported on another entity; any that carry RRC's allocation or production sharing
  agreement flag. The path of a bore and the unit behind a horizontal are not known here.
- **3, the production.** The months of its cycle in three states (filed with a volume, filed with nothing, not
  filed), its sums over the filed months, its last twelve months, any month flagged not filed that carries a figure,
  any closed month a later dump changed, and where its oil and gas went in the latest full calendar year, by RRC's
  disposition codes.
- **4, similar wells.** By the rule below.
- **5, geology and completion.** For each well bore, what the wells store holds: depth (true vertical for a
  horizontal), completion date, lateral length, the formation it landed in by the formation tops filed, casing, the
  frac job disclosed to FracFocus, its parent or child class, and its latest test.
- **6, rights.** RRC's records name an operator by number and say nothing of ownership. No recorded document is
  read into a dossier yet, so every item of title is listed as not known.
- **7, water, disposal, power, transport.** The oilfield lens at the mean of the wells' surface points: each of its
  rows with its own reach and its stores' dates. The rows were written for a parcel and speak of that point as the
  centroid; the section's first statement says so. The power, rail and highway lines read a parcel's own record and
  are silent at a point, which is said once.
- **8, permits and obligations.** The shut-in dates and plug flags on its well bores, its operator's standing where
  the P-5 status is not the active one, the operator number's financial assurance option, and the lens's rows on
  drilling permits, inspection violations, loss reports, orphan wells and seismicity.
- **9, cash flow.** Its last twelve months' gross volumes, and EIA's Texas first purchase price for those months
  as a range. The price is never multiplied by the volume. The roadmap's limit is the reason: "Market benchmark
  price is not realized net price. Reported production is not profit." A cash-flow range needs the interest's
  decimal, the realized price, taxes and costs, and the section lists them as not known.
- **10, three open questions.** By the rule below.

## Similar wells, by rule

A comparison is made only for an entity that is one horizontal well's own: the only well bore on file for it, on no
other entity. Its like are the horizontals within the design read's 3 mi that are each the only well bore of their
own entity, with a first year and a lateral length on file; that landed in the same formation by the formation tops
filed for each; and that first produced within 24 months of it. Five are needed. The figure compared is the first
twelve months in barrels of oil equivalent per 1,000 ft of lateral, gas at 6 mcf to the barrel.

Texas reports oil by lease, so most horizontals share a lease and have no first year of their own. The sentence
counts them out loud at each step, so a reader sees how few wells a like-for-like comparison rests on. Where fewer
than five are left, no comparison is made and the counts are given as the reason.

The test of "the only well bore of its own entity" is made on the production store's index for both the well and
its like, so a lease that another bore's filings also name is not taken for one well's own.

## Three open questions, by rule

Title is always the first: who owns what, and whether the title is clear. The other two are the first two that
apply, in a fixed order.

- For an entity that produced in its last twelve months: its months not filed; its operator's standing, where the
  P-5 status is not the active one; what a well bore that also reported elsewhere made on each entity; which of
  several wells make the production; what the oil and gas sold for and what the lease costs to run; the cost to
  plug its wells.
- For one that made nothing in them: its months not filed; its operator's standing; the cost to plug its wells;
  whether anything would bring it back.

## The codes' meanings

Each comes from RRC's own document, never from memory.

- **Shut-in date.** RRC's Oil and Gas Well Bore System user's guide (last updated May 20, 2019), `WB-SHUT-IN-DATE`:
  "THIS DATA ITEM REFLECTS THE DATE THAT ALL WELLS IN A WELLBORE HAVE BEEN INACTIVE."
- **Plugged.** The same guide, `WB-PLUG-FLAG`: "INDICATES WHETHER OR NOT WELL BORE HAS BEEN PLUGGED."
- **Allocation and production sharing agreement.** The same guide: "'Y' = WELL IS AN ALLOCATION WELL", and of the
  other flag, "PERTAINS TO HORIZONTAL WELLS (PRODUCTION SHARING AGREEMENT)."
- **P-5 status and financial assurance option.** The operators store's code tables (`oil-operators.md`).
- **Disposition codes.** The dispositions store's table (`oil-dispositions.md`).

## Martin County's five cases

`build_dossier_cases.py 317` chooses them, and nobody else does. The pool is the 6,389 entities RRC's county table
puts first in Martin County that the production store holds. Each case has a test; among the entities that pass it,
the one in the middle is taken when they are sorted by their oil and condensate plus gas at 6 mcf to the barrel over
their filed months, then by key. That is a typical lease, never the best or the worst. An entity already chosen is
not chosen again.

| case | its test | passing | chosen | well bores |
|---|---|---|---|---|
| single-well | an oil lease with one well bore on file, not horizontal, that has reported on no other entity, with at least ten of its last twelve months filed and production in them | 503 | `O-10-045664` | 1 |
| multi-well | an oil lease with five or more well bores on file, at least ten of its last twelve months filed and production in them | 373 | `O-10-063353` | 11 |
| inactive | an entity that has produced, whose cycle reaches the store's latest month, with nothing produced in its last twelve months and at least three of them not filed | 72 | `O-10-037347` | 2 |
| horizontal | an entity with one well bore on file, a horizontal that has reported on no other entity, first reported in 2016 or later, with twelve months or more and production in its last twelve | 1,768 | `O-10-057362` | 1 |
| transferred | an entity three or more operator numbers have reported, the latest taking over in the last five years, with at least ten of its last twelve months filed | 779 | `O-10-045039` | 1 |

The record is `data/oil/dossier_cases/317.json`, built 2026-11-11 from the dump listed 2026-10-27, with reports through
2026-08.

## Held to RRC's rows, a second time

The stores' own builds hold every entity to RRC's tables statewide. This holds the five to them one row at a time,
by a reading that shares no code with the builders. It reads the dump's lease table (79,374,069 rows), disposition
table (48,872,690 rows) and county table (77,212,240 rows), keeps the rows of the five (671, 554 and
670), and splits each line only as far as its first name column, so no lease, operator, field or county name
is read.

| case | months in the dump | filed | not filed | equal to the store | disposition code-years, all equal | counties |
|---|---|---|---|---|---|---|
| single-well | 151 | 150 | 1 | 151 | 42 | Martin, as the store has it |
| multi-well | 21 | 21 | 0 | 21 | 11 | Martin, as the store has it |
| inactive | 271 | 265 | 6 | 271 | 51 | Martin, as the store has it |
| horizontal | 60 | 53 | 7 | 60 | 17 | Martin, as the store has it |
| transferred | 153 | 151 | 2 | 153 | 35 | Martin, as the store has it |

All 656 months are equal: the filed flag, the four volumes and the operator number of each. All 156
disposition code-years are equal, and each entity's county is the one the store gives. No row was duplicated. The
dump also holds rows past the store's latest month for each entity, which the store does not count and this does
not either.

## Counted once

The five entities have 16 well bores between them. 16 report on one entity alone, and none on
more than one. An entity's months are its own, so a total over entities counts each month once however many well
bores report on it, and a well bore's production is never added from the well.

## What it is not

- **Not a title opinion, an appraisal, a reserve estimate, a forecast or a statement of anyone's revenue.** RRC's
  records do not say who owns what. A price beside a volume is context.
- **Five entities are not the county, and a typical lease is not a sample.** The record says what was held to the
  source. For everything else the stores' own builds answer.
- **The rows around the wells were written for a parcel.** They are read at one point, the mean of the wells'
  surface points, which for a long lateral or a scattered lease is not where every well is.
- **No name.** RRC's names for a lease, an operator and a field are not kept; the numbers find them in RRC's own
  records.

## Still open

- Whether the product shows WTI and Henry Hub beside EIA's Texas first purchase price is Ethan's to decide; the
  dossier shows the Texas price alone until then.
- Title. Nothing recorded is read into a dossier, and the county records work is a separate track.
- The design read's floor for a first year of almost nothing is undecided, and the comparison here uses no floor.

## Checked

The ETL suite holds the ten questions to the roadmap's words; the three open questions to the rule on made-up
leases; the dossiers of four Martin County entities chosen by rule (an oil lease of one well bore, one of three or
more, a gas well, an entity in more than one county) to their form, with every statement's stores existing and
dated and the production equal to the sum of the entity's filed months; a well bore on more than one entity to one
dossier for each, their production adding up to the total that counts each entity once; the comparison to a store
against rows made from it, and to a single barrel changed; the second reading to keeping no name; and the Martin
County record to the stores, where the rule must pick the same five today.
