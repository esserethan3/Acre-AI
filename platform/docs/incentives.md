# The Developer Incentives Engine

Which state, local and federal programmes a project on this parcel can
reach, what each needs, what each is worth at typical terms, and the
site's net effective development cost after them — so two sites can be
compared on what they cost once the county, the city, the school district
and the state have each done what they usually do.

`platform/etl/incentives.py` reads `data/incentives/programs.yaml`, where
every programme carries the statute it rests on, who decides, what a
project must bring, the day it was last checked, and the platform's
confidence in its reading (*encoded* from the statute or the published
rules; *typical* where the statute sets a ceiling and the value is a
usual local policy; *discretionary* where the authority decides case by
case and no figure is put on it; *expired*).

## The programmes

| Programme | Authority | Decides | Valued as |
|---|---|---|---|
| County tax abatement | Tax Code ch. 312 | the commissioners court | the county's rate on the improvements, 50–100% for 10 years, discounted |
| City tax abatement | Tax Code ch. 312 (inside the city limits only — a city may not abate in its ETJ) | the city council | the city's rate on the improvements, 50–100% for 10 years, discounted |
| JETI school-tax value limitation | Government Code ch. 403 subch. T (HB 5, 2023) | the Comptroller, the school district, the Governor | the district's M&O rate (75% of its rate) on half the eligible property (three quarters in an Opportunity Zone) for 10 years, discounted — for manufacturing, utilities, natural resources, R&D and critical infrastructure with the county's population tier's investment and jobs met; a data center is not a named category and is marked *uncertain*, not valued; renewables excluded |
| Data center sales-tax exemption | Tax Code § 151.359 / § 151.3595 | the Comptroller | 6.25% on the equipment share of the build at $200M and 20 jobs; local sales tax still due |
| Enterprise Zone refund | Government Code ch. 2303 | the Governor's office on the city's or county's nomination | $2,500 a job (up to 500) at $5M–$150M invested, $5,000 at $150M–$250M, $7,500 at $250M+ |
| Texas Enterprise Fund | Government Code § 481.078 | the Governor, the Lieutenant Governor and the Speaker | $2,000–$8,000 a job where 75 jobs (25 in a county under 50,000) and a competing state are on the table — listed as *Ask*, not counted in the total |
| Skills Development Fund | Labor Code ch. 303 | the Texas Workforce Commission with a college | $1,000–$2,000 a trainee, at most $1M a project |
| Texas Capital Fund | Texas Department of Agriculture (CDBG) | the city or county applies | $250k–$1.5M for public infrastructure, non-entitlement (county under 200,000) only |
| Chapter 380 / 381 agreement | Local Government Code § 380.001 / § 381.004 | the council or the court | *Ask* — no figure until the authority puts one on the table |
| Type A / Type B corporation | Local Government Code chs. 501–505 | the city's EDC | *Ask* — inside a city that holds the sales tax |
| Freeport | Tax Code § 11.251 | each taxing unit | *Ask* — a distribution or manufacturing inventory; the appraisal district lists the units |
| Pollution control | Tax Code § 11.31 | TCEQ and the district | *Ask* |
| Opportunity Zone | IRC § 1400Z-2 | the fund | *Eligible* inside a designated tract — a benefit to the equity's cost, not a cost of the project; not valued |
| Chapter 313 | expired 31 December 2022 | — | *Expired* |

## The arithmetic

- **Improvements.** An abatement and the limitation run on the value the
  project adds. For an industrial or residential program that is the
  residual's vertical cost; for a data center, whose residual prices a
  served site per MW and not the campus, it is $8–12M a MW of shell,
  mechanical and electrical on the load asked — a rule of thumb, said so.
- **Jobs.** The ask's own figure where it gives one, else 0.3–0.5 a MW
  (at least 20) for a campus and 0.6–1.2 per 1,000 sq ft (at least 25)
  for a building at 30% coverage of the developed ground.
- **Investment.** The budget's site basis plus the improvements — what a
  programme's threshold counts.
- **Rates.** The parcel's known taxing units from `landtax` — the county,
  the school district, the city — per $100 (2025). A unit not matched
  leaves its programme *likely* and unvalued rather than guessed.
- **Present value.** A stream of forgiven taxes over the programme's
  years at an 8% discount rate; the programmes file names it.
- **The net.** The whole investment less the present value of the
  programmes marked eligible or likely; the discretionary ones are shown
  with a figure where a rule allows (the Enterprise Fund) and left out of
  the total. Per acre and per MW where the ask names a load.

Every value is an estimate at typical terms; the county's guidelines, the
city's, the school district's consent, the Comptroller's determination
and the Governor's office decide, and nothing is granted until an
agreement is signed. The notes say so on every answer.

## Where it shows

- **The site page.** An Incentives card after the development budget: the
  jurisdiction line (the county and its population tier, the city or the
  ETJ, the school district, the zone, the rates), the two headline
  estimates, the programmes in reach and to ask for as a table with their
  status, terms, value and whom to ask, the ones not in reach folded
  away with the reason, and the jobs and improvements assumed.
- **Compare sites.** Four rows on the comparison: the programmes in
  reach, their present value, the investment before, and the net effective
  cost (per MW where a load is asked).
- **The memo.** Section 14, after the budget and the feasibility: the
  estimates, the table and the notes.
- **The API.** `GET /api/site/{county}/{apn}/incentives.json` (`use`,
  `load_mw`) — the block, the facts, the memo's lines and the status
  labels; `GET /api/incentives/compare?sites=County:APN,County:APN`
  (up to eight; `use`, `load_mw`) — one row per site with the jurisdiction,
  the programmes in reach and to ask for, the present value, the
  investment, the net, the per-acre and per-MW figures, and the site with
  the lowest net named as the one to ask first.

## What it is not

A term sheet. Chapter 312 is a ceiling the statute sets and a policy each
court and council adopts; JETI is the Comptroller's determination on an
application the school district must consent to; the Enterprise Fund is
three officials' discretion; a Chapter 380 agreement is whatever the city
negotiates. The engine says which door to knock on, what to bring, and
what the usual answer is worth — the answer itself comes from the
authority. The programmes file carries the day each entry was checked;
the statutes move, and an entry past its year is a question before it is
a fact.

Tests: `platform/etl/test_etl.py` ("incentives engine") runs the engine
on the demo tract for a data center, an industrial program and a
residential one, inside and outside a city, in and out of an Opportunity
Zone, in a small county and a large one, and checks the eligibility of
each programme, the valuation arithmetic, the tiers, the caps, the net and
the facts; `platform/portal/test_portal.py` reads the site payload, the
route, the comparison and the memo.
