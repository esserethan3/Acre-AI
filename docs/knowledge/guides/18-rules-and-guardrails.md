# Rules and guardrails: what Acre AI will and will not do

These rules are not style preferences; each one exists because breaking it once cost something. They apply to the
code, to every document and film, and to anyone (person or AI) working on the program. Sources: `README.md`,
`ENGINE.md`, `ROADMAP.md` ("standing discipline"), `docs/AUTONOMY.md`, `docs/data-licensing.md`,
`platform/docs/data-rights.md`, `records_requests/deeds/EMAIL_RULES.md`, `CLAUDE.md`, the delinquency architecture, and
standing instructions from Ethan recorded in the project's working sessions.

## 1. Truthfulness of the numbers

- **Gate, then score.** A parcel that fails a blocking gate gets no score at all.
- **Unknown stays unknown.** A missing input is never filled with a guess or a zero; it widens the confidence band.
  Absence of a record is not a finding ("no delinquency found" is not "taxes current"; a city not on file is "unread",
  not "unzoned"; an unmeasured floodway is not "no floodway").
- **Every fact carries provenance** (source, as-of date, confidence) and a time-to-live; a reading past its TTL is not
  a reading.
- **Fact, estimate, confirm** — every figure says which it is.
- **Bounds, not points**, wherever the source is a bound (lot yield, thickness intervals, cost ranges).
- **Primary source beats summary; archive every fetched document; re-verify on TTL.** A draft is not law; check the
  document's status (the five checks of `rulesgate.py`) before encoding a figure.
- **Assessed is not asking; asking is not a sale; a model is not a valuation.** Value kinds are never averaged.
- **Planning-level only** (−20% / +35%): built to rank parcels and kill bad ones, not to bid. Nothing here is legal,
  financial, tax or investment advice; statutory items need a Texas land-use attorney before capital moves.
- **A screening result is not a finding** of profitability, utility capacity, legal access or development approval.
- **No promises of power or water** — the engines say who must answer and what to ask.
- **Model confidence, or agreement between two readers, is not independent verification.**
- **Never claim background processing will continue** unless a real process has been started and its persistence is
  established.

## 2. Privacy and conduct

- **Owner names, mailing addresses, situs and legal descriptions never leave the licensed county files** — not into the
  index, a map, a memo, an export, an API answer, a film or a document. Products carry ownership *flags* only. The one
  exception is the portal's acquisition CRM, where a workspace writes its own contacts on its own deal, read by the
  acquisition routes alone.
- **Distress signals** (probate, heirship, tax delinquency) route to a **SENSITIVE** conduct queue and never into a
  ranked buy list; owner outreach on a SENSITIVE parcel is a human decision.
- The delinquency layer's **PII wall** is a type boundary: the publishable parcel summary has no owner fields at all.
- **Names alone are insufficient** for a confirmed parcel or person match; a clerk row matches a parcel only by the
  county-scoped instrument number.
- **A machine-generated history is never labelled a certified title opinion**, nor a statement of current ownership.
- In films and demonstrations: private parties' names, signatures and amounts on scans are covered; the TWDB well
  report's owner and address blocks are covered; the cover lists live only in a gitignored file.
- Private site locations from separate research pilots are never published.

## 3. Data rights and licences

- The position: **public-domain data with no recurring vendor licence fee** — with the exceptions named (the roll's raw
  values, share-alike open data, vendor-licensed sources).
- Every connector declares a licence; untagged means restricted. Scores, composites, bands and conduct flags are Acre's
  own work product; raw attribute values belong to their source. `purge_licensed()`, `redact()` and attribution make
  contract terms demonstrable.
- **Regrid**: subscription cancelled; on 2026-10-09, on Ethan's instruction, every Regrid-derived file (the Burnet Data
  Store export, the county file built on it, its index, caches and every committed Burnet derivative, removed from the
  branch's history) was destroyed, and the uploaded Regrid exports found later were destroyed on 2026-10-12. Burnet stays
  out of the index until rebuilt from StratMap. (Standing permission had been obtained in writing before any processing:
  AI-assisted development allowed, no AI training, no third-party sharing.)
- Never scrape against terms; never bypass a captcha, login wall, bot challenge or robots rule; honour each records
  vendor's robots rule.

## 4. Money, outreach and approvals

- **Everything outside the repository is a draft until Ethan says to send it.** No emails, letters, portal or form
  submissions, purchases, fee acceptances, orders or licences without Ethan's explicit go-ahead.
- **County clerk campaign** (`records_requests/deeds/EMAIL_RULES.md`): quoting phase; counties that have quoted get no
  more emails; never repeat a question a clerk answered or resend to anyone who replied; a follow-up to an
  acknowledgement is a short check-in; use the contact the county gave; record every draft, send and reply in
  `clerk_replies_tracker.csv`; when unsure, ask Ethan.
- **No-paid-API constraint**: no purchased records, no paid OCR or LLM APIs, no uploading a delivered archive to a new
  service, no contact with anyone, without separate authorization.
- No API key or credential is committed, echoed, or used by automated work without authorization.
- Bright lines from `docs/AUTONOMY.md`: spend money, contact people or agencies, publish or send anything, move capital,
  delete or overwrite data or history one did not create — always ask first.

## 5. Records and files

- **Preserve original files unchanged.** Do not delete user data to make room.
- **Martin County's work resumed for the proof of concept** on 2026-11-11, once the statewide layers Ethan set as the
  bar were on `main`; the title tracer stays paused. The delivered Martin archive's outputs serve as a read-only
  example of the method (see 13-land-records-and-deeds.md), and Martin documents never support Hill Country tracts.
- The vendor's drive link for the Martin delivery lives only in the `ACRE_LGS_LINK` environment variable — never stored
  in a file, a commit or a document.
- `cad_local/` (county files, index, portal database, raw downloads, skip-trace output, cover lists) is gitignored and
  never published; derived lead files are local-use only.

## 6. Engineering

- Work on the feature branch `claude/real-estate-scoring-platform-ncahlg`; push only there; open a pull request only
  when asked.
- Run the suites CI runs (`sh platform/checks.sh`) before committing scoring or popup changes.
- Write county files only through `cadio`; never overwrite an enriched county with a fresh conversion.
- Generated documents are rewritten from the data by their generators — never hand-edited into disagreement.
- Never disable TLS verification or route around the environment's proxy.
