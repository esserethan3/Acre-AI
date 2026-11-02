# Regrid — procurement playbook

Step-by-step for the enterprise conversation. Companion to `docs/data-licensing.md`,
which holds the license language itself. Verified against Regrid's published
schema and support docs 2026-08-08.

**Posture for the whole engagement:** you are pricing an option, not filling a
hole. Texas parcels are already free (TxGIO StratMap), flood/slope/demographics
are already free (FEMA, USGS 3DEP, Census). Regrid sells *statewide ownership
and mailing-address coverage in one schema* — real value, but not a dependency.
Never let the conversation reframe it as one.

---

## Step 0 — Free diligence, before you contact anyone

Do this first. It costs nothing and it changes the entire call.

### 0a. Pull the coverage report

Regrid publishes a monthly **coverage report** — per-county fill rates for every
field, including `saleprice_pct` and `saledate_pct`. Public explorer:
`demos.regrid.com/coverage/`; the spreadsheet is linked from their monthly
"Parcel Data Update" blog posts.

Pull fill rates for the 14 corridor counties on exactly four fields:

| Field | Why it matters |
|---|---|
| `owner` | the acquisition sub-score's spine |
| owner mailing address (Addresses group) | absentee / out-of-state detection — **the actual reason to buy** |
| `last_ownership_transfer_date` | tenure, and flags non-arms-length transfers after last sale |
| `saleprice` | **expect near-zero.** See 0c |

If mailing-address fill is below ~85% in Kendall, Bandera, Gillespie, Real —
the small rural counties where the data is hardest — the core value proposition
is weaker than the pitch will suggest. Know that number before the call.

### 0b. Price the self-serve floor

`app.regrid.com/store` sells single counties self-serve, spreadsheet or full
shapefile, with premium add-ons. Buy nothing — just record the per-county price.
That is your **anchor**: fourteen counties at store price is the number any
enterprise quote has to beat or justify.

### 0c. Confirm the Texas sale-price gap yourself

`saleprice` is documented as "Last Sale Price — **from Assessor's data**."
Texas is a **non-disclosure state**: assessors don't receive sale prices. So the
field should be largely empty statewide. Their own docs add the second trap —
low values like $1 "typically indicate administrative transfers rather than
market transactions and shouldn't be used as property value proxies."

Verify it in the coverage report, then hold it. If anyone gestures at valuation
or comps as justifying a premium tier, you can answer with their own numbers.
**Regrid does not close the revenue gap** (`ENGINE.md` §A). Don't pay as if it does.

### 0d. Read the schema and triage the fields

`support.regrid.com/parcel-data/schema`. Sort every field group into three buckets:

| Bucket | Groups | Position |
|---|---|---|
| **Already free — refuse to pay** | Environment & Risk (FEMA + USGS 3DEP live), Socioeconomics & Markets (Census ACS), Infrastructure & Proximity (OSRM + FCC), Parcel Geometry (TxGIO), Assessment & Tax (county CAD) | say so plainly; it shrinks the bundle |
| **The actual buy** | **Addresses** (41 attrs, owner mailing, USPS-validated), **Ownership** (`owner`, `unmodified_owner`, `previous_owner`, `owntype`, `lbcs_ownership`), **`last_ownership_transfer_date`**, Legal Description & Subdivision | this is what you're paying for |
| **Verify before valuing** | Sales & Transfers (3 fields) | see 0c |

One gap worth knowing: **there is no absentee or owner-occupancy field.** You
derive absentee by comparing owner mailing address to situs address. That's fine
— but it is another derived work, so it belongs in the permission you negotiate.

---

## Step 1 — First contact

Enterprise form at `regrid.com/enterprise` · **parcels@regrid.com** · **(888) 4RE-GRID**.
Email is better than the form — it creates a written record from message one.

> **Subject:** Enterprise parcel data — Texas, derived-analytics use
>
> Hi —
>
> I'm evaluating Regrid for Acre-AI, a land-acquisition scoring platform covering
> the Texas Hill Country corridor — currently 14 counties (Travis, Hays, Comal,
> Blanco, Burnet, Llano, Gillespie, Kendall, Bandera, Medina, Guadalupe,
> Atascosa, Williamson, Real) with a path to statewide.
>
> What we'd use is narrow: owner attributes, owner mailing addresses, ownership
> classification, and last ownership transfer date, statewide in one schema. We
> already source geometry from TxGIO StratMap and flood, slope, and demographics
> from federal feeds, so I'm looking at the ownership and address side
> specifically rather than a full enrichment bundle.
>
> The reason I'm coming to enterprise rather than the data store: our output is a
> **derived score**. We compute a 0–100 from parcel attributes and deliver that
> score and a written scorecard to clients — the underlying licensed attribute
> values aren't resold or redistributed. The standard API terms restrict
> extracting or processing Data in derivative works outside the web and mobile
> applications, so I'd rather scope that permission correctly in the agreement up
> front than discover it at renewal.
>
> Could we set up a call? Two things ahead of it would help:
>
> 1. The current coverage report for those counties — specifically fill rates for
>    `owner`, owner mailing address, and `last_ownership_transfer_date`.
> 2. Your standard enterprise agreement, so I can review the derivative-works,
>    caching, and termination language before we talk price.
>
> Thanks,
> [name]

Why it works: it names a real use, shows you've read the terms, pre-empts the
upsell by scoping the bundle yourself, and asks for two artifacts. A rep who
sends both is worth working with. A rep who sends neither has told you something.

---

## Step 2 — The call, first ninety seconds

Set the frame before they run their deck.

> "Quick context so we don't spend time in the wrong place. We're not looking for
> a full enrichment bundle — flood, slope, and demographics we already pull from
> federal sources, and Texas parcel geometry is free from the state. What we'd be
> buying from you is statewide ownership and mailing-address coverage in one
> normalized schema, and the reliability of the refresh.
>
> The part I need to get right today is the license, not the price. Our product
> is a computed score derived from parcel attributes. Your standard terms restrict
> derivative works outside the app and require written approval. I want to
> understand what that approval looks like and what it costs, because if it isn't
> available, the rest of the conversation doesn't matter."

Then stop talking. How they handle that determines everything after.

---

## Step 3 — The questions, in order

Ask in this sequence. The license questions come first on purpose: no answer
there makes the data questions moot.

### License — ask these first

**1. Derived output.** *"Our deliverable is a 0–100 score computed from your
attributes, plus a written scorecard. The score goes to a client as a PDF and as
a CSV export, and through our API. Can the agreement name those four artifacts —
in-app view, PDF, CSV export, API response — as permitted derived output?"*

- **Good:** "Yes, that's a standard rider / we'll scope it in the order form."
- **Bad:** "That's fine, nobody enforces that." → *Then you'll have no problem
  putting it in writing.* Never accept comfort in place of a clause.

**2. Redistribution vs. display.** *"Two different things and I want both priced.
One — a client sees a parcel boundary in our map. Two — a lender receives a PDF
containing licensed attribute values, not just the derived score. Which is
covered and which needs an add-on?"*

**3. Caching and refresh.** *"Attributes land in our PostGIS and get re-scored on
a schedule. How long may we hold them, and is there a refresh obligation? I need
a number, not 'reasonable.'"*

Tie it to their refresh cadence — if they push monthly, a 30-day staleness
obligation is coherent. If they refresh rural Texas counties annually, a monthly
obligation is unenforceable and you should say so.

**4. Termination.** *"Your terms require destroying all parcel records on
termination. I can commit to purging licensed attributes — we tag fields by source
and can prove the purge. What I can't do is recall a scorecard delivered to a
client eighteen months ago. Can we carve out derived output already delivered,
and get a wind-down window?"*

**This is the one to hold the line on.** A clause you'd breach by default is worse
than no deal.

**5. Sublicensing.** *"The grant is non-sublicensable. If a client downloads a CSV
with licensed values in it, are they holding data they need their own license
for? If so, we need an end-user pass-through, or we design the export to exclude
licensed values."*

Either answer is workable. Not knowing which is not.

**6. Attribution and audit.** *"What credit is required, and where? And what audit
rights do you hold — with what notice?"* Attribution is cheap; trade it.

### Data quality — ask after the license clears

**7.** *"Walk me through fill rates on owner mailing address for Bandera, Real,
Kendall, and Gillespie."* You already know the answer from Step 0. You're testing
whether they'll tell you.

**8.** *"What's the actual refresh cadence for rural Texas counties — not the
national average?"* Their County Metadata (Verse) table has last-full-pull dates.
Ask for it.

**9.** *"Texas is non-disclosure and `saleprice` comes from assessor data. What's
your real Texas fill rate on that field?"* You know it's near zero. This question
is a calibration check on the rep, and it kills any comps-based upsell before it starts.

**10.** *"How do I report a bad parcel and what's the correction turnaround?"*
The engine's whole discipline is provenance; a vendor with no correction path is
a vendor whose errors become yours.

### Commercial — last

**11.** *"What are your standard tiers for a Texas-only ownership-and-address
license, and what does the derivative-works permission add on top?"*

Get the rider **priced separately**. If it's bundled you can't tell what you're
paying for, and you can't compare renewal to renewal.

**12.** *"Can we start with a term-limited pilot — the 14 corridor counties, six
months, full derivative-works permission in place — before committing statewide?"*

De-risks both sides and it's a normal ask. A vendor who refuses a scoped pilot on
a defined county list is telling you the coverage won't survive contact.

**Do not name a budget first.** You have a store-price anchor from Step 0b. Let
them quote.

---

## Step 4 — What to leave the call with

1. The **enterprise agreement** as a document, not a summary.
2. The **coverage report** for the 14 counties.
3. The **County Metadata / Verse** table — last full pull date per county.
4. A **written answer on derivative works**, in email, naming the four artifacts.
5. The **rider priced separately** from the base license.

If you get 1, 2, and 4, the call succeeded regardless of price.

---

## Step 5 — Before signing

- Read the derivative-works and termination clauses **yourself**, against
  `docs/data-licensing.md`. Verbal assurances don't survive account-manager turnover.
- **The purge path is built — demo it.** Field-level licenses on every connector,
  row-level `parcels.license` in PostGIS, redaction on all three export paths,
  and `etl/purge_licensed.py` to execute a termination clause. It was proven end
  to end on 7,715 parcels against a live database: loaded under
  `proprietary:regrid`, scored, exported with every attribute value withheld and
  every score intact, then purged to zero rows under that code with the derived
  scores untouched. Showing counsel a working purge is a materially stronger
  position than promising one — and it is the honest basis for asking that
  **delivered derived output be carved out** of clause 4, since that is the one
  thing the purge deliberately cannot reach.
- Have a lawyer read the indemnity and audit sections. That's the part this
  document doesn't cover.

## Walk-away conditions

- Derivative-works permission won't go in writing.
- Termination requires destroying derived output already delivered, with no carve-out.
- Price is justified by a valuation or comps story the Texas coverage report
  contradicts.
- They won't scope a pilot to a named county list.

None of these are bluffs. Texas parcels are free, the corridor is 14 counties,
and the engine runs today without Regrid. Walking away costs you convenience,
not capability — which is exactly why you can afford to.
