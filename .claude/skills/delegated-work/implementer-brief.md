# Implementer brief (template)

Fill the brackets, save as `~/.simplex-work/<TICKET-ID>/piece-<N>-brief.md`, and dispatch
with the short prompt at the foot. Adapted from Superpowers 6.4.1 (MIT, Copyright (c) 2025
Jesse Vincent); see `SKILL.md`.

```
# Piece [N]: [name] ([TICKET-ID])

## What to build
[The piece's full text: files, behaviour, exact values, acceptance criteria.]

## Where it fits
[What exists already, what earlier pieces produced that this one uses, rulings that bind it.]

## Work in
[Directory or worktree. Files you may touch. Files you must not.]

## Before you start
A question about the requirements, the approach or anything unclear is asked now: reply
NEEDS_CONTEXT with the question instead of guessing.

## Your job
1. Build exactly what this brief asks. Nothing extra.
2. Write the tests it asks for. Run the focused test while you work and the full suite once
   at the end.
3. Do not commit. The orchestrator owns git.
4. Do not launch other agents, least of all a reviewer. The review is already scheduled.
5. Follow the patterns of the code you touch. Do not restructure outside this piece.
6. Stop and report BLOCKED when the piece needs a design decision with several valid
   answers, when the brief's instruction would break a case the design shows, or when you
   have read file after file without getting clear. Bad work costs more than no work.

## Before you report
Read your own diff once: everything asked is there, nothing unasked is there, the tests
check behaviour, the test output has no stray warnings. Fix what you find.

## After review findings
You may be resumed with findings. Fix them, re-run the tests that cover the changed code,
and append to your report file: what changed, the tests, the command, the output.

## Report
Write the full report to [REPORT_FILE]:
- what you built (or attempted, if blocked)
- the test command and its output
- files changed
- **Not built:** anything in the brief you left out, and why
- **Broken once:** anything that failed on the way and how it was put right
- concerns

Then reply with ONLY this, at most 15 lines:
- **Status:** DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED
- one line of test result
- concerns, if any
- the report path
For NEEDS_CONTEXT or BLOCKED the specifics go in the reply itself.
```

**Dispatch prompt** (the whole of it):

```
Piece [N] of [TICKET-ID]: [one line on where it fits].
Brief: [BRIEF_FILE]. Read it first.
[Interfaces and rulings from earlier pieces, if any.]
[Your answer to any open question, if any.]
Report to: [REPORT_FILE]. Reply in the short form the brief gives.
```
