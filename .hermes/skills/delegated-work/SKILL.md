---
name: delegated-work
description: The brain's procedure for handing work to subagents - every ticket sized S, M or L first, the size choosing how much runs and which agent variants run it, pieces built strictly in order with briefs that make each agent read the earlier pieces, a fix loop capped at two rounds, briefs and reports as files, tickets.db and memory.db as the only record. Load it before the first dispatch of any delegated ticket.
---

> **Hermes (develop-hermesTUI):** this is develop's procedure, run with Hermes's tools. To
> dispatch an agent, call `delegate_task` with `tasks: [{"goal": <the dispatch prompt>, "agent":
> "<role>"}]` (`agent` inside each task; a top-level `agent` is refused), the same role names as below (`implementer-s/-m/-l`,
> `project-implementer-s/-m/-l`, `code-reviewer-m/-l`, `rechecker`, `verifier`, `researcher`,
> `scribe`, `prototyper`, `project-prototyper`; roles are `.hermes/agents/<role>.md`), and the
> work ticket's id first in the `goal`: a sized role is refused when that ticket has no size or one
> the role does not serve, as on develop. The role's model and effort come
> from that file, and its instructions are added to the task for you; never put a model or an
> effort in the task. "Resume the same agent" = `delegate_task` with `action` steer/message to
> that `subagent_id` when it is still alive, else a new task whose context names the report
> file. The brief templates are in this folder.

# Delegated work

The orchestrator (the main session) sizes, plans, writes briefs, records and commits. Subagents
build, review and re-check. This file is the procedure; the always-on rules are in `CLAUDE.md`
under "Delegated Work" and apply even when this file is not loaded.

**The process is sized to the ticket, never the other way round** (SIMP-D1-200, user decisions
2026-11-04). One fixed heavy procedure for every task was the root cause of builds that took days:
small work was cut into many pieces and every piece paid for a build, a review, a fix and a
re-review on the top model setting.

## The record (SIMP-D1-079)

What is recorded where, at the moment it happens, is the table under "The record" in
`docs/rules/420-delegated-work.md`; sizing the ticket is recorded as section 1 below says.

No progress file, ledger or report is ever the record of what is owed or decided. Files in
the scratch folder are papers: losing them loses no decision and no debt.

The scratch folder is `<repo>/.work/<TICKET-ID>/` in the checkout the ticket belongs to (the project's for its prefix, the brain's for SIMP), a folder git ignores; `simplex review-package --ticket <ID> --init` prints it. Config key `work_dir` moves every folder under one root.
`simplex review-package --ticket <ID> --init` creates it and prints the folder and the base.

Agents take their model and effort from their definition file. A dispatch never passes a
model or an effort, and a hook refuses one that does. The size picks the variant, and the
variant carries the model.

## 1. Size the ticket first

Before any brief is written, give the ticket a size and record it:
`ticket_update.py --id <ID> --size S|M|L --note "Size M: <one-line reason>"`. The user can
overrule it; a size changes only by the same command with a new reason.

| Size | When | Who builds | Review | Fix rounds |
|---|---|---|---|---|
| **S** | At most 2 files and about 50 changed lines; the brief can state every change exactly; no design choice; no stored-data, schema or migration change; no guard, hook or security logic | `implementer-s` (brain) / `project-implementer-s` or the project's `<project>--<role>-s` | none: the orchestrator reads the diff and the test output | none |
| **M** | One coherent change in one repo, at most about 10 files, that one implementer builds in one go | `implementer-m` / `project-implementer-m` / `<project>--<role>-m` | one, at the end, by `code-reviewer-m` | at most 2, re-checked by `rechecker` |
| **L** | Anything larger than M, or any risky kind that needs more than one implementer run: a schema or data migration, several subsystems, more than one repo, or guard logic with many callers | `implementer-l` / `project-implementer-l` / `<project>--<role>-l` | only after a piece a later piece builds on (below), and one final review by `code-reviewer-l` | at most 2 per review, re-checked by `rechecker` |

- **S and M are one piece.** Only L is split, into **at most 3 pieces**. Work that seems to need
  more than 3 is more than one ticket: split the ticket, not the work.
- **A project role without the size.** A project role that declares no sizes is one agent,
  `<project>--<role>`, used for every size. A role that declares only some sizes uses the ticket's size
  when declared; otherwise the smallest declared size larger than the ticket's (an S ticket with only
  `-m` and `-l` uses `-m`); otherwise, when every declared size is smaller, the largest declared one.
- **When in doubt, size up.** Guards, refusals and checks that other code relies on were where most
  real defects were found (SIMP-D1-200 diagnostic), so they are never S.
- **An S build that turns out bigger** (the implementer reports a concern about correctness, or the
  diff touches what the brief did not name) is re-sized to M on the ticket and gets its review.
- **An edit of a few lines that needs no new test** stays with the orchestrator on any size. On S
  it needs no review; on M and L the review still happens.
- The orchestrator builds a piece itself in one other case only: work that needs tools no available
  implementer has. It then writes the report file itself and says so in the ticket note; the review
  (on M and L) stays with a separate agent.
- **The numbers are estimates**, not measurements (user decision 2026-11-04, SIMP-D1-202):
  revisit them after a few tickets with `simplex cost`.
- **The agent guard checks the size.** A launch of a sized agent (`*-s`, `*-m`, `*-l`, and the
  `rechecker`) is refused when the first ticket id in its description (else its prompt) names a
  ticket with no size, or one whose size the variant does not serve; one that names no ticket is
  refused too. The refusal names the ticket, its size and the variant to use.

## 2. Strict sequence (user decision 2026-11-04)

- One piece at a time, in order. **No piece starts until the previous one is built, reviewed when
  its size calls for it, fixed and committed**, in any repo or worktree. Never two implementers at
  once, on one checkout or several.
- An agent never works blind on what came before: each brief names the earlier pieces' commits,
  reports and diffs, and the implementer reads them first (section 3).

## 3. Writing the brief

Write the brief from `implementer-brief.md` to a file. Every brief carries:

1. **Why**: one or two sentences of intent, and what done looks like written as behaviour someone
   can check. The implementer asks (NEEDS_CONTEXT) when the brief's wording and its intent disagree.
2. **Who else uses this**: before writing it, search the code (and the docs, when docs describe the
   behaviour) for everything that reads, calls, checks or describes what the piece changes, and list
   it with file:line. Say for each whether the piece updates it or must leave it. A brief gap here
   was the commonest cause of findings: one guard updated, its sibling missed.
3. **Earlier pieces** (L only): the base commit, and for each earlier piece its commit, report path
   and diff, with what it produced that this piece builds on. The implementer reads them and the code
   they changed before writing anything, and says in its report how its piece connects to them.
4. **Exact scope**: files it may touch and files it must leave. Something outside the scope that
   the change makes wrong is never silently left: it goes in the report under **Seen, not touched**.
5. **Safe shell** (every brief, any agent that runs commands, a verifier's included): the
   implementer template's item 7, word for word. Claude Code's built-in delete check (`rm` with a
   wildcard after a variable, the working folder or above, a command it cannot parse) asks the
   user even in bypass mode, and a background agent waits unseen until they answer: 5 hours on
   2026-11-05 (SIMP-D1-205).
6. **The failure** (bug tickets; others: None; SIMP-D1-228): no brief is written until the symptom
   is reproduced or recorded as not reproducible, the running program is checked against the code
   on disk, and the cause is written with its evidence. A cause outside what the user named goes to
   the user first (`CLAUDE.md`, "The user reports a bug"). The brief's `## The failure` carries the
   reporter's words, the reproduction, the failure path, the cause labelled verified or inferred,
   and the user's answer to a reframe. On an L bug ticket every piece's brief repeats it, and the
   last piece's first need in the conflict table (section 4) is the reporter's scenario with the
   symptom gone.
7. **Later pieces** (L only; S and M: None; SIMP-D1-229): the needs rows of the conflict table
   (section 4, step 2) that name this piece. The implementer builds so that each is there and
   reports, per need, where it is (file:line) or why it is not.

**Before the dispatch, check your own brief** (no extra agent; SIMP-D1-226): is everything that uses
the changed thing listed? Is the intent stated, and could the implementer tell from it which of two
readings is meant? Is every acceptance criterion checkable? On L, are the earlier pieces named with
their commits, and the later pieces' needs? On a bug ticket, does The failure carry the reproduction?
**Then read it once as its reviewer:** what does this brief order that a reviewer will call a
defect? Take each line that orders something exact (a rule, a value, a wording, a name, a file
limit, "the same as X", a ruling). Open the code it rests on now: is what the brief says about it
true? Walk every kind it covers (each kind of failure, each mode, each state): in which one does
obeying it give a wrong or a silent result? Does the list of files the piece may touch let the
implementer obey every "reuse" and "do not duplicate" line? Does it agree with every ruling recorded
on the ticket since the plan? What fails is changed in the brief, ruled and recorded, or asked of
the user before the dispatch; it is never left for the review to find. Write
`brief check: <what it changed, or "no change">` in the dispatch note.
Fix the brief, then dispatch.

The dispatch prompt holds five things only: one line on where the piece fits, the brief's path,
rulings that bind it, your answer to any open question, the report path. Never paste a plan, a
transcript or an earlier report into a prompt. Never make an agent read a whole plan.

## 4. Before the first dispatch of an L ticket

When the cut needs more reading than fits beside the build (a phase, a subsystem not read before),
send a read-only survey to `researcher` first, from a brief in the scratch folder, with the report as
a file. The survey proposes; steps 1 to 4 stay yours. What it needs from a command (ticket texts,
`git log`, `git status`) you put in a file beside the brief first: `researcher`'s shell runs only the
pixelbrowse runner (SIMP-L3-083).

1. Cut the work into at most 3 pieces. One piece is what one implementer can build and one
   reviewer can read in one pass; cut only where a later piece builds on what an earlier one
   produced.
2. Write the conflict table as a note on the ticket. One row per pair of pieces that share a file or
   an interface, written from the later piece (SIMP-D1-229): first what it needs (every field, every
   distinction it must show, every failure it must tell apart), then what the earlier piece is
   briefed to produce, then each need nothing produces. A rule both pieces would apply gets one
   owner, and the row says how the other gets the answer. "Expects exactly those" is not a row. One
   row per piece: whether its own text agrees with itself. A table with no rows is a scan that was
   not run. The needs rows go into the earlier piece's brief under Later pieces (section 3, item 7).
3. Rule on every conflict before any dispatch, and record each ruling (the record, above).
4. Decide which pieces get a review of their own: only a piece that introduces an interface, a
   schema or a stored format a later piece builds on. Note the decision on the ticket. Every other
   piece is covered by the final review.

## 5. One piece

1. **Base.** `simplex review-package --ticket <ID> --init` prints the base. Put it in the
   dispatch note. The base comes from the ticket's own checkout; when the implementer works in a
   worktree, run the command from that worktree or pass `--repo <worktree>`. The `checkout:` line
   names the checkout it read; check it before the dispatch note.
2. **Brief** (section 3), then **dispatch** the size's implementer. Every sized launch (implementer,
   reviewer, rechecker) puts the work ticket's id first in its `description`: the agent guard checks the
   size against the first ticket id there, and only with none there against the first in the prompt.
   Note the dispatch on the ticket (agent id, scratch folder, base, and the `brief check:` line of
   section 3).
3. **The status word** the implementer returns:
   - `DONE`: go on to step 4.
   - `DONE_WITH_CONCERNS`: read the concerns. One about correctness or scope is settled first (on S
     it re-sizes the ticket to M); an observation is noted and the work goes on.
   - `NEEDS_CONTEXT`: supply what is missing and resume the same agent.
   - `BLOCKED`: change something before trying again: more context, a ruling, or a re-size. Never the
     same dispatch twice.
4. **S:** read the diff and the test output yourself, check the report's Seen, not touched list, and
   commit. No review agent.
5. **M, and an L piece that gets its own review:** `simplex review-package --ticket <ID> --base <base>`
   writes the diff file and prints the head; run it from the same checkout as step 1 and check that its
   `checkout:` line names the checkout the implementer worked in. Dispatch the size's reviewer
   (`code-reviewer-m` / `code-reviewer-l`) from `review-brief.md` with three paths (brief, report, diff
   file) and the binding constraints copied word for word. The reviewer returns two verdicts: built as
   asked, and built well. A reply missing either is not a review.
6. **L piece with no review of its own:** check the report and the test output, commit, and go on;
   the final review covers it.
7. **Grades, then your own check (SIMP-D1-245, user decision 2026-11-13).** Critical: wrong or
   harmful as built. Important: the piece cannot be trusted until it is fixed. Minor: polish. The
   reviewer's grade is a claim, never a ruling: you are the higher-tier model and the one answerable to
   the user. Before any fix round, open the review file and take each Critical and Important finding
   (and a Minor whose claim surprises you): check it with one focused look at the code, data or file it
   cites. Is the claim true? Can the failure happen here, in this checkout and the user's setup? What does
   it cost the user's goal if left? Then rule each one, with the check you ran, on the ticket:
   **fix** (it starts a fix round), **accepted limit** (the user is told), **own ticket** (an entirely
   new bug), or **rejected** (the claim is wrong, with the evidence). Only findings ruled fix, a "not as
   asked" verdict you confirmed, or a "could not verify" item you confirmed start a fix round. Minor
   findings never do; they are recorded as findings on the ticket and the final review is pointed at
   them. Tell the user the rulings in the reply, not the reviewer's list. (The case: a fix round was sent
   for a clash with another computer's overrides file that a ten-second check showed was tracked in git
   and held no clash, alpaca TBOT-D1-212.)
8. **Never tell a reviewer what not to flag.** If a prompt says "do not flag", "at most Minor" or "the
   plan chose this", stop and remove it. A finding the plan itself mandates is yours to rule on, in the
   record, before anything is changed or dismissed.
9. **Fix rounds: at most 2 per review.** A round is one fix dispatch and one re-check, the count kept in
   the ticket's notes (`fix round 1/2: 3 addressed, 1 open`). Both rounds resume the same implementer
   with the findings word for word; if it can no longer be resumed, a fresh agent of the same variant
   is told that the piece was attempted before and that it now owns it, and reads the report file for
   what was tried. The re-check goes to `rechecker` from `re-review-brief.md`: each finding ADDRESSED
   or NOT ADDRESSED, and new breakage in the fix diff only. Its diff runs from the head the previous
   review saw to the new head. The orchestrator never fixes a finding in a piece an implementer built;
   in a piece it built itself it makes the fixes, and the re-check stays with `rechecker`.
10. **At the cap** every open finding gets one of three ends, on the ticket: fixed, accepted as a limit
    the user is told about, or promoted to its own ticket. The closure guard refuses to park or close a
    ticket with an open finding, so nothing is dropped.
11. **Complete.** Tests pass, the orchestrator commits, the ticket gets a `HAND-OVER:` note (what is
    done, what is next, the last dispatch). When the context is large, stop there and ask the user to
    `/clear`; the next session's digest shows the newest such note on a RESUME line. The line reads
    open, in-progress, blocked and parked tickets only, so the note goes on the ticket that still
    carries work: a note on a ticket closed `done` or `wont_fix` is not shown.
12. **Live state waits on nothing silent (SIMP-D1-214).** When the change reaches the running system
    only through a later run or a user action (a timer, a button, a restart, a migration step), the
    reply to the user names that action, who does it, and the date it must happen by; "on the next
    run" is not enough when nothing schedules that run. The implementer's report lists it under
    **Live state**, and the checklist makes it a dated step, never an "expected, do not report"
    line. (alpaca TBOT-D1-191: five live drones' sell dates waited on a dispatch nothing ran.)

## 6. After the last piece of an L ticket

One review of the whole ticket by `code-reviewer-l` (`--base` is the commit before the first piece),
pointed at the open and accepted findings on the ticket and at every piece's Seen, not touched list.
Then at most 2 fix rounds, each re-checked by `rechecker`, and the three ends above for whatever
remains. A change the user asks for after the final review is a finding with its fix round when it
is part of this work, or a new ticket; never a fourth piece (SIMP-D1-229).

End with **Rulings I made**: every decision entry written to memory.db for the ticket, in order, each
with what it costs if wrong. The list comes from memory.db, not from recollection.

## 7. Hardening a fast build (SIMP-D1-208, user decisions 2026-11-05)

A fast build (rule file 420, "Fast mode") is code no one has checked: the ticket carries `--fast <sha>`,
the code sits on `fast/<ID>-<slug>` in a worktree in the scratch folder (`<repo>/.work/<ID>/tree`), and the `prototyper`'s short report says what it built and what
is rough. The user said "keep it". Their words are now the acceptance test.

1. **Size it M or L, never S** (the ticket tool refuses S while the mark is set): an S build skips
   review because its brief stated every change, and a fast build had no such brief. Use the usual
   numbers on the fast diff.
2. **Brief file** from `implementer-brief.md`, written before the review: Why (the user's
   confirming words, quoted, as Done looks like), Who else uses this (searched as usual: the
   prototyper never searched), scope. It serves the reviewer as "what was asked" and the fix rounds
   as their brief.
3. **Diff:** `simplex review-package --ticket <ID> --base <fast sha> --head fast/<ID>-<slug>`.
4. **Review** by the size's reviewer from `review-brief.md`, with the prototyper's report as the
   report. Add to the prompt: list every test the change lacks, as findings graded like any other
   (a behaviour the user confirmed with no test is Important); and say whether the code is a sound
   base. "Not a sound base" is a **rebuild**: first `ticket_update.py --id <ID> --fast none --note
   "Rebuild: <review file>"`, then sections 1-6 as new work with the fast branch as the spec; the
   worktree and the fast branch are removed once the rebuild is merged.
5. **Fix rounds** as section 5, steps 7-10: the size's implementer fixes the findings and writes the
   missing tests, `rechecker` re-checks, at most 2 rounds. The brief's Work in names the worktree;
   `review-package` runs with `--repo <worktree>`. Commits go in the worktree with native git
   (`git -C <worktree> commit`): `git_commit.py` commits the main checkout.
6. **Finish:** full suite, the checklist and its agent pass when the ticket is user-facing (mark it
   then), merge the fast branch into the working branch, remove the worktree and the branch
   (`git -C <repo> worktree remove <worktree>`, `git -C <repo> branch -d fast/<ID>-<slug>`), `ticket_update.py --id <ID>
   --fast none --note "Hardened: <review file>, <rounds>"`, and close the usual way.

## Reports

An agent writes its full report to the file its brief names and replies in at most 15 lines:
the status word or verdicts, counts, what matters, the path. Read the reply; open the file
when something looks off, and always for a review or a re-check, whose findings you check yourself
before ruling on them (section 5, step 7). An agent whose definition has `Write` without `Edit` can write
only inside the scratch folder (a hook refuses a Write-tool call anywhere else; it does not see the shell), so "read-only" agents can and
must save their report. A brief with no report path gets the full report in the reply.
A report's file name never starts with `report`, `summary`, `findings` or `analysis` (any case):
Claude Code refuses a subagent's Write of such a `.md` file (seen in 2.1.306, SIMP-D1-137); the rule is kept on Hermes so reports name the same way. Name
it after the piece: `piece-1-report.md`, `review.md`, `final-fix-report.md`.
The agent guard refuses a launch that names such a file, in the prompt or in a brief file it names (SIMP-D1-196).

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
without warranty of any kind. The sizing, the strict sequence, the two-round cap and the brief
sections Why, The failure, Who else uses this, Earlier pieces, Later pieces and Seen, not touched
are simplex_mind's own (SIMP-D1-200, SIMP-D1-228, SIMP-D1-229).
