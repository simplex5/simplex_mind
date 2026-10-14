# Review brief (template)

For the review of one piece, and for the whole-branch review at the end. Fill the brackets
and use it as the dispatch prompt of the `code-reviewer` agent. Adapted from Superpowers
6.4.1 (MIT, Copyright (c) 2025 Jesse Vincent); see `SKILL.md`.

Never add a sentence that tells the reviewer what not to flag.

```
Review of [piece N of TICKET-ID | the whole branch for TICKET-ID].

## What was asked
Brief: [BRIEF_FILE]
Constraints that bind it, word for word:
[CONSTRAINTS]

## What the implementer says was built
Report: [REPORT_FILE]
Treat it as claims to check, including every stated reason for a choice.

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

[Whole-branch review only: findings already recorded on the tickets, to triage:
[OPEN_AND_ACCEPTED_FINDINGS]]

## Report
Write the full report to [REVIEW_FILE] in the format your definition gives (two verdicts,
then findings graded Critical, Important, Minor). Reply in at most 15 lines: both verdicts,
the count per grade, each Critical and Important finding in one line with file:line, the
path.
```
