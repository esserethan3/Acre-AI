# How we work — the operating agreement

The point of this file is to let the build keep moving without you approving every
step, while keeping a hard fence around the few things that are genuinely yours to
decide. Set the fence once; run freely inside it.

## The loop
You say **"go"** (or *next / continue*). I take the **top open item in `ROADMAP.md`**,
build it end to end, run it, commit and push to the feature branch, and report at the
checkpoint. I do not stop mid-item for routine approvals. When an item is done I check
its box and move to the next on the following "go." If you want me to advance on a
schedule even while you're away, say so and I'll set a recurring trigger — otherwise it
stays checkpoint-per-go, which is the safer default for a build that will inform real
purchases.

## Parked by the operator (do not work on until told)
- **Visual / UI work is deferred.** The dashboard and the parcel-scorecard page
  stay as they are; no new visual features or polish until we're further down the
  road and the operator reopens it. Effort goes to data, connectors, and scoring.

## Green light — I do these without asking
- Write, run, refactor, and test code; run the models and the scorer.
- Build connectors against data that is **free, public, and terms-permitting**.
- Update the dashboard, the roadmap, and the docs.
- Commit and push to `claude/real-estate-scoring-platform-ncahlg`.
- Make ordinary engineering calls (naming, structure, which library) and note them.

## Bright lines — I always stop and ask first
- **Spend money** — paid data, paid APIs, any account with a card.
- **Contact real people or agencies** on your behalf. The two phone calls
  (well driller, land broker) are yours; I prepare, you dial.
- **Scrape anything whose terms forbid it**, or bypass a login / robots block.
- **Any real-owner outreach** on a SENSITIVE-band parcel (probate, heirship,
  delinquency) — conduct rules govern, and that's a human decision.
- **Send anything outside this repo and your private artifacts** — publishing,
  emailing, posting.
- **Move capital, or present output as investment / legal / tax advice.**
- **Delete or overwrite** data or history I didn't create.

## What "ready to sell" honestly means
I can drive the *software* to shippable — a tool that scores a real parcel from real
feeds with an honest confidence band — and I'll keep the number truthful rather than
flattering. The parts only you can do (the calls, counsel sign-off, and the decision to
commit capital) I will flag plainly at the checkpoint, never fake to look finished.
"Perfect" isn't the bar; *trustworthy and operable* is.
