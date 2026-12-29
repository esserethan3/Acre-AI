# Acquisition CRM and Offer Generator

The deal on a parcel, kept where the deal is worked: the letters of intent
and the offers a workspace sends, the counters that come back, the people
on the other side, the calls and emails along the way, the deadlines each
round sets, and the history of the whole negotiation — with the owner's
name and address held apart from everything that ranks, memos or exports.

`platform/portal/offers.py`; the routes in `platform/portal/app.py`; the
tables `contacts`, `offers`, `comms` and `tasks` in `platform/portal/db.py`.

## What is isolated, and how

The ranking engine reads the statewide index and nothing else; the index
holds no name, no address, no situs and no legal description, and never
has. The CRM adds one table where a name is written — `contacts`, a
workspace's own people on its own deal — and that table is read by the
acquisition routes alone, for the caller's workspace alone:

- the site payload carries `acquisition`, which is `offers.summary` — the
  rounds, the prices, the per-acre figures, the statuses, the dates, the
  gap, the counts of open and overdue tasks — and not one field from
  `contacts`;
- the memo's section 13 carries the same table of rounds and the same
  lines; `_acquisition_html` is written so it cannot reach a contact. An
  external consultant reads the memo's copy, which is written without them
  and says so (`guest.py`); a link for anyone to the client's own opens for
  them too, and to send one is the client's own act;
- exports read `sites` and the index, never `contacts`;
- an external consultant on the project is refused the negotiation
  altogether (403) — the pipeline stage on the site page is what they see,
  without the reason that an offer or a call gave it. The site payload, the
  project's page, the alerts, the digest and the deadlines leave it out for
  them as well (`guest.py`); a deadline that is assigned to them is told;
- the letter text is stored with the offer and served back to the
  workspace as a download; it may name the addressee, because the
  workspace wrote it, and it goes nowhere else.

The portal test adds a contact with a name, an email, a phone and an
address, drafts and sends letters, records a counter, and then checks the
site payload, the memo and the alerts for every one of those strings.

## The opening the evidence supports

`offers.suggest(site)`:

| Figure | From | Rule |
|---|---|---|
| Anchor | the price card's estimated acquisition (closed comps, an asking price, or the roll) | — |
| Ceiling | the residual land value's middle case | the most the program can pay for the land and still return its margin |
| Opening | anchor × 0.90, to the nearest $1,000 | never over the ceiling; when the ceiling sits under the anchor, ceiling × 0.85 and a line saying the deal needs the owner at the program's price |
| Walk-away | the lowest of the ceiling, the comparable-implied value and anchor × 1.15 | — |
| Earnest money | 1% of the price, to the nearest $5,000, at least $10,000 | — |
| Termination option | 0.25% of the price, $2,500–$50,000 | the TREC option fee |
| Feasibility | 150 days for a campus, 120 for a plant, 90 for a subdivision | with two 30-day extensions at $25,000 each |
| Closing | 30 days after the feasibility period | — |
| Open for | 10 business days (5 on a counter) | — |

With no market fact and no card, the roll's land value anchors the opening
and the note says so; with no value at all there is no opening, only the
reason.

## The contingencies, from the facts

Title and survey, the feasibility period, a Phase I and a surface waiver
from the mineral estate are always in. Where the General Land Office's lease
map has the land at the tract's center, the one point tried, as land whose oil
and gas are the State's, the condition says so and asks first for what a
seller there can bring: every lease of them and each lessee's agreement to
limit its use of the surface; on Relinquishment Act land the surface owner's
part, if any, of what each pays from closing; on land the State leases itself
any waiver of surface rights the State gave when it sold the land. For any
part of the tract whose oil and gas are not the State's the waiver is still
asked for, and the buyer may terminate where these leave the surface open to
drilling. Where the State has a part of the oil and gas, or a royalty, the
waiver stands and the condition says so. Where the map files the land as one
whose surface the State owned too, the title condition asks how the State
parted with it (`stateleases.owner`, 2026-12-26). Where that office maps a
pooled oil and gas unit over the tract's center, the mineral condition also
asks the seller for its recorded designation, which names the tracts committed
to it, and for any division order the seller holds (`pooledunits.over`,
2026-12-26). The rest are read from the site:
the utility's written confirmation where the load is 5 MW or more and no
capacity request is verified; the district's permit path (or a test well)
where water is asked and no water request is verified; the city's zoning
inside a city, a plat or development agreement in an ETJ; a TxDOT access
permit within 400 m of a state highway; the rollback tax on the seller
where the tract is under special appraisal; the floodplain where more than
5% is mapped; the mapped corridors where the encumbrance layer measured
any; the price per surveyed acre where the roll and the outline disagree
by more than 5%. A verified answer drops its contingency. The buyer unticks
what the contract will not carry.

## The letters

Three, written from the site's own facts and the offer's terms and stored
with the offer, editable before it goes out:

- **Letter of intent** — the price and the per-acre figure, the earnest,
  the option, the feasibility period and its extensions, the closing,
  access, confidentiality, brokers, the conditions, the expiry; it says it
  is not binding except for confidentiality and access.
- **Offer to purchase** — the same terms on the TREC Unimproved Property or
  Farm and Ranch form, the general warranty deed, the title policy, the
  mineral estate, the conditions.
- **Response to a counter** — their figure, our earlier one, our answer,
  and what else changed.

## Rounds, counters and the pipeline

An offer is `draft → sent → countered | accepted | rejected | expired`, or
withdrawn; a rejected, expired or withdrawn one reopens as a draft. Their
counter is recorded against the offer it answers (which becomes
*countered*) and is *sent* the moment it is recorded — it is on the table;
our response is a counter of ours, drafted with its letter, answering
theirs. `offers.history` numbers the live rounds, reads our last sent
figure and theirs, the gap between them, the days since the first letter,
the open and overdue deadlines and the stage the deal implies.

The pipeline follows the deal, forward only: the first outbound call,
email, letter or meeting moves an identified or viewed site to
*contacted*; a sent LOI or offer moves it to *LOI*; an accepted one to
*diligence* — each with its reason on the site's history. A rejected or
closed site is not moved.

## Deadlines

A sent letter sets its own: the response date (the letter's expiry), and on
an offer the earnest money, the end of the feasibility period and the
closing as they would fall. A counter received sets the date to answer it;
an acceptance sets the contract to send. Anyone adds a task with a date and
a kind; the monitor (`monitor.py`, `due_tasks`) turns a deadline within two
days, or past, into an alert once. `GET /api/tasks?scope=open|overdue|week|done`
lists the workspace's deadlines across every site with the project and the
stage; the project page lists its own.

A deadline is a day in Texas, and it is overdue once that whole day has
passed there (`texasday.py`, which every list, count, alert, memo and the
calendar feed ask). Until 2026-12-27 it was the server's clock that judged:
a task due today was told as overdue from six in the evening, and a letter
drafted at seven bore the next day's date.

## Where it shows

- **The site page.** An Acquisition card after the verification: the
  headline (ours, theirs, the gap, the rounds, an acceptance), the rounds
  table with each letter's download and its actions, the opening the
  evidence supports with the buttons to draft the LOI or the offer (a
  drawer with every term and the conditions to tick), the deadlines with a
  checkbox and a form, the people (workspace only, said so on the card),
  the communications log and its form.
- **The project page.** A Deadlines card: the open tasks on the project's
  sites, soonest first, overdue in red.
- **Compare sites.** Three rows: the offer on the table, their last figure
  and the gap, the deadlines.
- **The memo.** Section 13: the rounds table and the lines; section 17's
  next actions say to answer the counter, to follow up on a letter out, or
  to execute the contract on an acceptance, and name the next deadline.
- **The API.** `GET /api/site/{county}/{apn}/acquisition`;
  `POST /api/site/{county}/{apn}/contacts`,
  `PATCH|DELETE /api/contacts/{id}`; `POST /api/site/{county}/{apn}/offers`
  (its letter names the program at the target on the address, which is the
  page's), `PATCH /api/offers/{id}`, `GET /api/offers/{id}/letter`;
  `POST /api/site/{county}/{apn}/comms`, `DELETE /api/comms/{id}`;
  `POST /api/site/{county}/{apn}/tasks`, `PATCH|DELETE /api/tasks/{id}`,
  `GET /api/tasks`. Admins and analysts write; viewers read; external
  consultants are refused.

## What it is not

Legal advice or a contract. The letters are drafts on the terms a Texas
land deal usually carries; the buyer's counsel and the TREC or negotiated
form govern, and the LOI says it is not binding. The opening is arithmetic
on the site's own evidence, not an appraisal; the walk-away is a planning
figure the buyer sets. The CRM does not send anything — a letter is
downloaded and goes by whatever channel the buyer uses, and the log records
that it went.

Tests: `platform/etl/test_etl.py` ("acquisition CRM and offer generator")
checks the opening arithmetic, the ceiling and walk-away rules, the
contingencies read from the facts and dropped by verified answers, the
three letters, the history's rounds, gap, days, tasks and stage, the memo
lines, the deadlines a sent letter sets and the validation;
`platform/portal/test_portal.py` runs a deal end to end — a contact, an
LOI drafted, edited and sent, their counter, our response, an acceptance
moving the site to diligence, a call, a task overdue on the workspace
list, the project page and the alert — and reads the site payload, the
memo and the alerts for the contact's name, email, phone and address.
