# Review brief (template)

For the review of an M ticket, of an L piece that gets its own review, and for the final review
of an L ticket. Fill the brackets and use it as the dispatch prompt of the size's reviewer:
`code-reviewer-m` for M, `code-reviewer-l` for L. Adapted from Superpowers
6.4.1 (MIT, Copyright (c) 2025 Jesse Vincent); see `SKILL.md`.

Never add a sentence that tells the reviewer what not to flag.

```
Review of [the build of TICKET-ID (M) | piece N of TICKET-ID (L) | the whole of TICKET-ID (L, final)].

## What was asked
Brief: [BRIEF_FILE]
Constraints that bind it, word for word:
[CONSTRAINTS]

## What the implementer says was built
Report: [REPORT_FILE]
Treat it as claims to check, including every stated reason for a choice.

## Joins and leftovers
Check where this change meets what was already there: everything the brief lists under "Who else
uses this", and on L the earlier pieces it names. A sibling of something changed here that was left
unchanged is a finding. Read the report's "Seen, not touched" list: say for each item whether it
must be fixed in this ticket.
[L piece reviewed on its own only: Later pieces will need: [THE_NEEDS_ROWS]. Say for each whether
what was built gives it.]

## The change
Base: [BASE]   Head: [HEAD]
Diff file: [DIFF_FILE]
Read the diff file once; it holds the commits, the files changed and the diff with context.
Look outside it only to check a risk you can name, one focused check per risk, and say what
you checked. Change nothing in the checkout.

## Tests
The implementer ran them; the output is in the report. Do not re-run the suite. Run one
focused test only when the code raises a doubt no existing run answers. Warnings in the
reported output are findings.

[Final review only: findings already recorded on the tickets, to triage:
[OPEN_AND_ACCEPTED_FINDINGS]]

## Report
Write the full report to [REVIEW_FILE] in the format your definition gives (two verdicts,
then findings graded Critical, Important, Minor). Reply in at most 15 lines: both verdicts,
the count per grade, each Critical and Important finding in one line with file:line, the
path.
```
