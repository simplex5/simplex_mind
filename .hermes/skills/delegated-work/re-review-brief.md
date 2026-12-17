# Scoped re-review brief (template)

For the re-check after a fix round (at most 2 per review). It is not a fresh review: the full
review already happened. Fill the brackets and use it as the dispatch prompt of the `rechecker`
agent.
Adapted from Superpowers 6.4.1 (MIT, Copyright (c) 2025 Jesse Vincent); see `SKILL.md`.

```
Re-check of fix round [R] of 2 for [the build | piece N] of [TICKET-ID].

## The piece
Brief: [BRIEF_FILE]

## The findings under check
[FINDINGS: the Critical and Important findings and "not as asked" gaps of the previous
review, word for word, one per bullet]

## The fix
Report (fix reports are appended at its end): [REPORT_FILE]
Fix base: [FIX_BASE] (the head the previous review saw)   Head: [HEAD]
Diff file: [DIFF_FILE]
Read the diff file once. Change nothing in the checkout.

## Scope
The findings above and the fix diff, nothing else. Give every finding a verdict. Look in the
fix diff for anything the fix itself broke. A problem outside the fix diff goes under "Out of
scope"; it does not hold this piece up.

## Tests
The fix report must name the tests that cover the changed code and show their output. Check
that against the diff. Do not re-run the suite.

## Report
Write the full report to [REVIEW_FILE]:
- **Findings:** each one ADDRESSED or NOT ADDRESSED with file:line. Attempted is not
  addressed: the defect must be gone.
- **New breakage in the fix diff:** graded Critical, Important or Minor, with file:line, or
  "none".
- **Out of scope:** or "none".
- **Round:** all addressed and no new Critical or Important breakage | findings remain open
  (list them).
Reply in at most 15 lines: the round line, the counts, each open finding in one line, the
path.
```
