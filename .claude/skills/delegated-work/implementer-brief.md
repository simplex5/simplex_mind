# Implementer brief (template)

Fill the brackets, save as `<repo>/.work/<TICKET-ID>/piece-<N>-brief.md` (S and M: `brief.md`), check
it against SKILL.md section 3, and dispatch the size's implementer with the short prompt at the foot.
Adapted from Superpowers 6.4.1 (MIT, Copyright (c) 2025 Jesse Vincent); see `SKILL.md`.

```
# [Piece N: name | Build: name] ([TICKET-ID], size [S|M|L])

## Why
[One or two sentences: what this is for and the problem it solves.]
Done looks like: [behaviour someone can check, one line each].
Used how: [the ticket's Screen line and the use facts: which thing, the user's route, what of the user's it holds, what else writes or reads it; each unknown named].
If the wording below and this intent disagree, reply NEEDS_CONTEXT instead of picking one.

## The failure
[Bug tickets only; others: "None". The reporter's words, quoted. The reproduction: the command or
steps and what they show. The failure path with file:line and values. The cause, labelled verified
or inferred. Whether the component the reporter named is at fault, and if not, the user's answer to
the reframe. On an L bug ticket every piece's brief repeats this section.]

## What to build
[Files, behaviour, exact values, acceptance criteria.]

## Who else uses this
[From your search: everything that reads, calls, checks or describes what this changes, with
file:line, each marked UPDATE (part of this work) or LEAVE (and why).]
Search for anything this list missed before you start, and handle it the same way: what the change
makes wrong is updated if it is in scope, or reported under Seen, not touched if it is not.

## Earlier pieces
[L only. Base commit. For each earlier piece: commit, report path, diff path, and what it produced
that this piece builds on. S and M: "None".]
Read these and the code they changed before writing anything. Build on what is actually there, not
on this summary; if they disagree, the code wins and you say so in your report.

## Later pieces
[L only. The needs rows of the ticket's conflict table that name this piece: what a later piece
needs from it (each field, each distinction it must show, each failure it must tell apart). S, M
and the last piece of L: "None".]
Build so that each is there. Your report says, per need, where it is (file:line) or why it is not.

## Work in
[Directory or worktree. Files you may touch. Files you must not.]

## Before you start
A question about the requirements, the approach or anything unclear is asked now: reply
NEEDS_CONTEXT with the question instead of guessing.

## Your job
1. Build what this brief asks, to its intent. Nothing unasked.
2. Write the tests it asks for. Run the focused test while you work and the full suite once
   at the end. For a bug fix, the test for the reported failure runs and fails before you change
   the code (your definition says how).
3. Do not commit. The orchestrator owns git.
4. Do not launch other agents, least of all a reviewer.
5. Follow the patterns of the code you touch, including what earlier pieces wrote. Do not
   restructure outside this work.
6. Stop and report BLOCKED when the work needs a design decision with several valid answers,
   when the brief's instruction would break a case the design shows, or when you have read file
   after file without getting clear. Bad work costs more than no work.
7. Never write a shell command that trips Claude Code's built-in delete check: it asks the user
   even in bypass mode, and you wait unseen until they answer (5 hours on 2026-11-05,
   SIMP-D1-205). Delete only files you name in full (`rm -f dir/a.tsx dir/b.tsx`), never with a
   wildcard or trailing slash after a variable (`rm -f $D/*.tsx`), never your working folder
   or a folder above it; one `cd` per command, and no subshell around a delete. Leftover
   scratch files may simply stay in your scratch folder.

## Before you report
Read your own diff once: everything asked is there, nothing unasked is there, the tests
check behaviour, the test output has no stray warnings. Fix what you find.

## After review findings
You may be resumed with findings. Fix them, re-run the tests that cover the changed code,
and append to your report file: what changed, the tests, the command, the output.

## Report
Write the full report to [REPORT_FILE]: everything your definition's report format lists (when it has one), and these:
- what you built (or attempted, if blocked)
- how it connects to the earlier pieces (L), or "no earlier pieces"
- what later pieces can rely on, per need under Later pieces: where it is (file:line), or why it
  is not there; or "no later pieces"
- **Failed first:** for a bug fix, the test, its failing output before the change, or why the
  failure cannot be shown in a test; "not a bug fix" otherwise
- the test command and its output
- files changed
- **Seen, not touched:** anything outside this work that the change makes wrong, with file:line
- **Not built:** anything in the brief you left out, and why
- **Broken once:** anything that failed on the way and how it was put right
- **Live state:** anything in the running system (data, processes, settings) that changes only after a later run
  or a user action, which action, and by when it must happen; "none" when the change is complete on commit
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
[Piece N of | Build of] [TICKET-ID], size [S|M|L]: [one line on where it fits].
Brief: [BRIEF_FILE]. Read it first.
[Rulings that bind it, if any.]
[Your answer to any open question, if any.]
Report to: [REPORT_FILE]. Reply in the short form the brief gives.
```
