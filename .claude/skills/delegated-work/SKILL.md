---
name: delegated-work
description: The brain's procedure for handing work to subagents - one implementer per piece, a review with two verdicts, a capped fix loop, briefs and reports as files, tickets.db and memory.db as the only record. Load it before the first dispatch of a plan or a multi-piece ticket.
---

# Delegated work

The orchestrator (the main session) plans, dispatches, records and commits. Subagents build,
review and verify. This file is the procedure; the always-on rules are in `CLAUDE.md` under
"Delegated work" and apply even when this file is not loaded.

## The record (SIMP-D1-079)

| What happens | Recorded at that moment in |
|---|---|
| An agent is dispatched or resumed (its id, scratch folder, base) | a note on its work ticket |
| A piece is complete | the ticket's status and a note; git has the commits |
| A finding is deferred or parked | a finding on the work ticket, or its own ticket when entirely new |
| A ruling is made for the user | memory.db (`--type decision --ticket <ID>`, with what it costs if wrong) and a ticket note |
| A brief, a report, a diff package, evidence | a file in the scratch folder, named in the ticket note |

No progress file, ledger or report is ever the record of what is owed or decided. Files in
the scratch folder are papers: losing them loses no decision and no debt.

The scratch folder is `<repo>/.work/<TICKET-ID>/` in the checkout the ticket belongs to (the project's for its prefix, the brain's for SIMP), a folder git ignores; `simplex review-package --ticket <ID> --init` prints it. Config key `work_dir` moves every folder under one root.
`simplex review-package --ticket <ID> --init` creates it and prints the folder and the base.

Agents take their model and effort from their definition file. A dispatch never passes a
model or an effort, and a hook refuses one that does.

## Before the first dispatch of a plan

1. Read the plan once. Split it into pieces: one piece is what one implementer can build
   and one reviewer can read in one pass.
2. Write the conflict table as a note on the plan's ticket. One row per pair of pieces that
   share a file or an interface: what the first produces, what the second expects, what you
   found. One row per piece: whether its own text agrees with itself (its tests against its
   code, the files it creates against the files later pieces touch). A table with no rows is
   a scan that was not run.
3. Rule on every conflict before any dispatch, and record each ruling (table above).

## One piece

1. **Base.** `simplex review-package --ticket <ID> --init` prints the base. Put it in the
   dispatch note.
   The base comes from the ticket's own checkout; when the implementer works in a worktree,
   run the command from that worktree or pass `--repo <worktree>`. The `checkout:` line
   names the checkout it read; check it before the dispatch note.
2. **Brief.** Write the brief to a file from `implementer-brief.md`. The dispatch prompt
   holds five things only: one line on where the piece fits, the brief's path, interfaces and
   rulings from earlier pieces, your answer to any open question, the report path. Never
   paste a plan, a transcript or an earlier report into a prompt. Never make an agent read a
   whole plan.
3. **Dispatch** one implementer. Never two implementers on one checkout at once. Note the
   dispatch on the ticket (agent id, scratch folder, base). Which one: the brain's own code
   goes to `implementer`; a project's code to the implementer its branch or its manifest
   defines (generated as `<project>--<name>`), else to the generic `project-implementer`. The
   orchestrator builds a piece itself in two cases only: an edit of a few lines that needs
   no new test, and work that needs tools no available implementer has. It then
   writes the report file itself and says so in the ticket note. The review and every
   re-review still go to a separate agent.
4. **The status word** the implementer returns:
   - `DONE`: build the review package and dispatch the review.
   - `DONE_WITH_CONCERNS`: read the concerns. One about correctness or scope is settled
     before the review; an observation is noted and the review goes ahead.
   - `NEEDS_CONTEXT`: supply what is missing and resume the same agent.
   - `BLOCKED`: change something before trying again. More context, a smaller piece, or a
     ruling when the plan itself is wrong. Never the same dispatch twice.
5. **Review.** `simplex review-package --ticket <ID> --base <base>` writes the diff file and
   prints the head; run it from the same checkout as step 1 and check that its `checkout:`
   line names the checkout the implementer worked in. Dispatch one reviewer from
   `review-brief.md` with three paths (brief, report, diff file) and the binding constraints
   copied word for word. The reviewer returns two verdicts: built as asked, and built well. A
   reply missing either is not a review.
6. **Grades.** Critical: wrong or harmful as built. Important: the piece cannot be trusted
   until it is fixed. Minor: polish. Critical and Important findings, a "not as asked"
   verdict, or a confirmed "could not verify" item start a fix round. Minor findings never
   do; they are recorded as findings on the ticket and the final review is pointed at them.
7. **Never tell a reviewer what not to flag.** If a prompt says "do not flag", "at most
   Minor" or "the plan chose this", stop and remove it. A finding the plan itself mandates is
   yours to rule on, in the record, before anything is changed or dismissed.
8. **Fix rounds.** A round is one fix dispatch and one re-review. At most five per piece,
   the count kept in the ticket's notes (`fix round 2/5: 3 addressed, 1 open`). Rounds 1 to
   3 resume the same implementer with the findings word for word. Rounds 4 and 5 go to a
   fresh agent told that the piece was attempted before and that it now owns it; it reads the
   report file for what was tried. The re-review (`re-review-brief.md`) is scoped: each
   finding ADDRESSED or NOT ADDRESSED, and new breakage in the fix diff only. Its diff runs
   from the head the previous review saw to the new head. The orchestrator never fixes a
   finding in a piece an implementer built; in a piece it built itself (the two cases of
   step 3) it makes the fixes and the re-review stays with a separate agent.
9. **At the cap** every open finding gets one of three ends, on the ticket: fixed, accepted
   as a limit the user is told about, or promoted to its own ticket. The closure guard
   refuses to park or close a ticket with an open finding, so nothing is dropped.
10. **Complete.** Tests pass, the orchestrator commits, the ticket gets its status and a
    `HAND-OVER:` note (what is done, what is next, the last dispatch). When the context is
    large, stop there and ask the user to `/clear`; the next session's digest shows the
    newest such note on a RESUME line. The line reads open, in-progress, blocked and parked tickets
    only, so the note goes on the ticket that still carries work: a note on a ticket closed
    `done` or `wont_fix` is not shown.

## After the last piece

One review of the whole branch (`--base` is the commit before the first piece), pointed at
the open and accepted findings on the tickets. Then one fix dispatch carrying the whole list,
one scoped re-review, and the three ends above for whatever remains. There is no second wave.

End with **Rulings I made**: every decision entry written to memory.db for these tickets, in
order, each with what it costs if wrong. The list comes from memory.db, not from recollection.

## Reports

An agent writes its full report to the file its brief names and replies in at most 15 lines:
the status word or verdicts, counts, what matters, the path. Read the reply; open the file
only when something looks off. An agent whose definition has `Write` without `Edit` can write
only inside the scratch folder (a hook refuses a Write-tool call anywhere else; it does not see the shell), so "read-only" agents can and
must save their report. A brief with no report path gets the full report in the reply.
A report's file name never starts with `report`, `summary`, `findings` or `analysis` (any case):
Claude Code refuses a subagent's Write of such a `.md` file (seen in 2.1.306, SIMP-D1-137). Name
it after the piece: `piece-1-report.md`, `review.md`, `final-fix-report.md`.

## Evidence before a claim

"Done", "fixed" and "passes" are stated only beside the command that showed it and its
output, run after the last change. An agent's report is a claim; the diff and the test
output are the evidence.

---

Parts of this procedure are adapted, in the brain's own words, from the
`subagent-driven-development`, `requesting-code-review` and `verification-before-completion`
skills of Superpowers 6.4.1 (https://github.com/obra/superpowers), MIT License,
Copyright (c) 2025 Jesse Vincent. Permission is granted there, free of charge, to use, copy,
modify and distribute the software, provided the copyright notice and the permission notice
are included in all copies or substantial portions; the software is provided "as is",
without warranty of any kind.
