# Meeting pack — ACRE AI workshop, 2026-09-24

Everything a presenter needs, in the order it is used. Prepared 2026-09-23 from the release build on
branch `claude/real-estate-scoring-platform-ncahlg`.

| File | What it is |
|---|---|
| `runbook.md` | how to open, warm and recover the portal; the three demonstration properties with their links; the five-minute and twelve-minute scripts (click / say / expect / if not); the segment where the group picks a property; the all-day agenda; known limitations |
| `executive-brief.html` | the one-page printable brief (print to PDF from the browser, Letter, no headers) |
| `evidence-register.md` | every number the meeting may hear: definition, calculation, source, geography and period, limits, and the command that reproduces it; timings with sample sizes |
| `evaluation-plan.md` | the fair evaluation: same properties, same written criteria, a thirty-day pilot with a named decision owner, acceptance criteria and a review date; no pricing or ROI |
| `hard-questions.md` | concise answers to the questions the group is likely to ask |
| `fallback/<commit>/` | PDF memos, comparison memo, CSV and GeoJSON exports generated from that commit, the README naming the commit, the index build date and the date — they open offline; `make_fallback.py` writes a new folder; `baseline_38ba7a0/` is the first release's pack with the rehearsal screenshots |
| `gap-register.md` | every gap the meeting exposed: issue, impact, evidence, next action, priority, status, verification, dependency |
| `presentation-script.md` | the six-minute script: time, click, words, the decision each screen supports, what must be on screen, the offline fallback and what not to say |
| `answer-sheet.md` | six short answers (freshness, water confidence, boundaries, coverage, valuation, title/access) and what is demonstrated vs in progress |
| `hosting-handoff.md` | what a hosted instance needs, in what order, and the rules that do not change (nothing deployed) |
| `recovery-inventory.md` | what is stored where, what the 2026-09-23 restart erased, what evidence is kept, how to restore |
| `evidence/` | committed aggregate evidence: `d1/` (district re-stamp) and `precision/` (layer audit, rebuilt-layer check, re-stamp before/after) |

The product is unchanged in scope by this pack: the meeting shows one workflow — find a property,
understand the findings, compare alternatives, inspect the evidence, save or export the decision brief.
