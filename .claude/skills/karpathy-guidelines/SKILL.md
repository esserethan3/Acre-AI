---
name: karpathy-guidelines
description: Behavioral guidelines to reduce common LLM coding mistakes. Use when writing, reviewing, or refactoring code to avoid overcomplication, make surgical changes, surface assumptions, and define verifiable success criteria.
license: MIT
---

# Karpathy Guidelines

Behavioral guidelines to reduce common LLM coding mistakes, derived from [Andrej Karpathy's observations](https://x.com/karpathy/status/2015883857489522876) on LLM coding pitfalls.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

## Provenance

Vendored verbatim from
[multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills)
at commit `2c606141936f1eeef17fa3043a72095b4765b9c2`, MIT licensed (declared in this file's frontmatter; the
upstream repository ships no LICENSE file). Everything above this rule is
upstream's text, unedited. Everything below is this project's.

## How principle 1 applies here

**"If uncertain, ask" is often unavailable in this repository, and the
principle still binds.** Much of the work here runs unattended — statewide
passes that take an hour, a research loop with no one at the keyboard — under a
standing instruction not to ask. A skill that says "stop and ask" would, read
literally, either halt that work or be ignored, and being ignored is worse: a
principle you have quietly suspended stops disciplining anything.

What principle 1 is actually against is *silently picking an interpretation*.
Asking is one way to avoid that; writing the assumption down where the next
reader will hit it is another, and it is the one available when nobody is
there. So, unattended, the rule reads:

- Take the branch that is wrong in the recoverable direction, and say which
  direction that is. A lot minimum encoded at the state floor understates
  yield; a figure invented from a summary overstates it. Prefer the first.
- Record the uncertainty as data, not as prose in a message that scrolls away.
  `county_rules.yaml` has `status: UNVERIFIED`, `material_unverified`, and a
  literal "THE ONE QUESTION" line naming who can answer it. That is principle 1
  discharged in a form that survives the session.
- Where a question genuinely blocks — proceeding either way would be unsafe or
  make the work useless if wrong — stop and leave the question, rather than
  guess and continue.

The rest of the principles apply unchanged, and principle 3 deserves a note:
this codebase's house style is long explanatory docstrings and commit messages
that argue for the change. "Match existing style, even if you'd do it
differently" governs — verbosity in *comments* is the convention here and is
not the overcomplication principle 2 is aimed at, which is about code.
