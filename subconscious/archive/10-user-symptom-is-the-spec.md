---
name: user-symptom-is-the-spec
summary: A user-reported bug is closed by their symptom disappearing in their scenario; a reframed diagnosis is surfaced before it is implemented.
moment: bug_report
keywords:
  - there's a bug
  - found a bug
  - a bug where
  - bug where
  - bug with
  - not working
  - doesn't work
  - isn't working
  - stopped working
  - still broken
  - still happening
  - bug is back
  - didn't fix
  - did not fix
  - not fixed
  - issue with
  - issues with
  - problem with
  - problem where
  - there's a problem
  - there's an issue
  - is broken
  - are broken
  - it crashes
  - crashing
source: 2026-08-11 ANML-D2-557 incident (SIMP-D2-063); moment-keyed 2026-09-27 (SIMP-D2-130)
---

## The user's symptom is the spec

You are seeing this because the user just reported a bug. Their scenario is the acceptance test.

Your diagnosis explains the bug. It does not replace it. The thing the user pointed at
is the deliverable; the mechanisms you found underneath are your implementation detail.

### Procedure

1. The moment a diagnosis concludes *"the component the user named is innocent — the
   real cause is elsewhere"*, stop. That sentence is a **scope change**, not a finding
   to act on. Present the reframe to the user before implementing anything: what you
   measured, why their framing doesn't match the mechanism, what you propose to fix
   instead. Their symptom, their call.
2. The acceptance test for a user-reported bug is fixed at report time and never
   migrates: **the user's reported scenario, reproduced end-to-end, with the symptom
   gone.** Their fight, their scene, their save — not a fixture that exercises the
   mechanism you found. A fixture proves your fix works; only their scenario proves
   their bug is gone. These are different claims, and only the second closes the
   ticket.
3. Fixing real bugs you found along the way does not discharge the original report.
   "I fixed two measured defects" and "I fixed what the user reported" can both be
   true, or only the first — and the ticket state must track the second. If you cannot
   reproduce their scenario yourself, the ticket parks at awaiting-their-verification;
   it is never closed on your authority.
4. Watch the ordering trap: the confidence from a *correct, measured* diagnosis of
   something adjacent is exactly what carries you past the moment you should have
   stopped. The better your side-findings, the more this piece applies.

### Example

"Health bars don't go down for enemies when they get hurt." Investigation proves the
bar rendering is flawless and finds two real, measurable bugs upstream — a duplicated
entity and attacks silently blocked by a corpse collider. The wrong move (taken, 2026-08-11):
fix both, verify both in controlled fixtures, close the user's ticket. The user's fight
still shows frozen bars; the session bought two real fixes at the cost of the user's
trust. The right move costs one message: "the bar itself is measurably fine — I found
two other bugs that could produce what you saw; here's what they are. Want me to fix
those, and will you re-test your fight after?" Then the ticket waits for their answer,
because only their fight can close it.

### Prevents

The confident wrong-target resolution: a ticket closed against the fixer's mechanism
while the reporter's symptom lives on. It reads as "you ignored what I asked" no matter
how real the side-findings were — and it converts good diagnostic work into lost trust,
because the one claim that mattered ("your bug is gone") was the one never tested.
