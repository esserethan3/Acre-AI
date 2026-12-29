# Full Deal Underwriting — every site an investment model

`platform/etl/underwrite.py` turns a site into an investment model from
what the platform already holds — the Development Cost Estimator's budget,
the residual land value, the price card, the parcel's tax rate — and the
planning assumptions in `data/costs/assumptions.yaml` (`underwriting:`).
Two deals:

| Deal | What happens | Exit |
|---|---|---|
| **Land play** | buy at the offer, pay closing (3%) and the rollback, carry the taxes, spend the entitlement soft costs ($250–600k: zoning or platting, studies, the interconnection request and its deposits, legal), secure power and water | a **share of the residual land value** of the program by case — what a developer can pay for the entitled, served land with the site work still to do and its margin kept — at 35–60% while no utility or district answer is verified (the buyer carries the interconnection risk) and 60–85% once the Verification card holds answers that cover the program: the utility's capacity and, for a data center, its water too (a refusal, or an answer short of the program, raises nothing); a land hold with no program exits at the offer plus 10–30% |
| **Develop and hold** | buy, do the site work and build the program over 18 months on a 55% construction loan at 8.5% interest-only, lease up over 6 months, hold stabilised 3 years | NOI at the exit cap rate: a data center at $140–190/kW-month NNN and 6.0–7.5%; industrial at $7.50–10.50/sf NNN and 5.5–7.0%; finished lots sold over 24 months at the residual's values |

## The model

Month-by-month cash flows: land and closing at month zero; the site work
and the build spread over the construction months; property tax every
month on the offer, and on the cost basis once built, at the parcel's
known units' rate (`landtax`; a 2.0% default where the units are not
matched, and the answer says which); the loan drawn pro rata with the
spend at the loan-to-cost and paid interest-only from equity; the exit
less 2.5% selling costs and the payoff.

From the flows: the unlevered and levered **IRR** (bisection on the monthly
rate, annualised), the **equity multiple**, the **NPV** at the discount
rate (12%), the **peak equity**, the **profit**, the cost and the exit per
acre — in a **low, base and high** case (the low case pairs the high costs
with the low values, the high case the reverse, the base the midpoints)
— and a **sensitivity** on the base: the offer ±20%, the exit ±20%, the
costs +20%, the hold +12 months, the rate +200 bps.

The verdict reads "land play: base levered IRR 14.2%, 1.3× equity, NPV
$0.4M at 12% on $3.1M of equity over 24 months; low 2.1%, high 27.9%; the
weakest sensitivity is −1.4%". A budget-less parcel, an unknown deal or a
parcel with no price evidence and no offer is refused with the reason.

## Where it goes

- **The site page** — the Financial feasibility card: the deal, an offer
  (blank: the price card's estimate), the hold, the loan-to-cost and the
  rate; "Run" answers with the three-case table, the sensitivity table, the
  base case in words and the notes; "Save to the site" keeps a named run.
- **`GET /api/site/{county}/{apn}/underwrite.json`** — `deal=land|develop`
  with the target's `use`, `load_mw`, `water_afy` and the overrides
  `offer`, `hold_months` (land), `hold_years` (develop), `ltc`, `rate`,
  `construction_months`, `discount_rate`, each range-checked; the answer
  carries the cases with their monthly flows, the sensitivity, the verdict,
  the words and the inputs.
- **`POST /api/site/{county}/{apn}/models`** (admin, analyst) saves a run —
  the inputs and the outputs without the flows — as the site's model;
  `GET …/models` lists them. The latest saved model rides on the site
  payload as `feasibility`, the pipeline site's events record it, and the
  memo's section 14 carries it after the budget and the residual.

## What it is not

A planning model, never a quote: the offer is an estimate until a seller
answers; the exit values, rents and cap rates are today's ranges; the loan
terms are typical; the taxes are the stamped rate on the offer and the
cost basis, not a district's appraisal of a project; utilities' operating
costs sit inside the NNN structure and the opex ratio. Nothing here is a
lender's or an appraiser's number, and every answer says so.
