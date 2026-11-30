# 410 Careful mode: user-facing changes ship with a checklist

Rule file 410 of the index in CLAUDE.md. Read it whole before the work it covers.

**This section is Careful mode (Modes).** A Quick ticket is not marked `--user-facing`, gets no
checklist and closes on the user's word in chat. Everything below applies to a Careful ticket, in
the brain and in every project.

A change is **user-facing** when it alters anything the user runs, reads, or sees: `simplex`
commands and their output, the session digest, hook markers, reports and checklists,
ticket/memory CLI behaviour. Internal refactors, tests, and hook internals
with no visible change are not. When in doubt, it is user-facing, unless it is docs-only.

**Docs-only changes (SIMP-D1-135, user decision 2026-10-21).** A change that edits only `.md`
files outside `src/` and `.claude/agents/`, or files under `docs/` or `testing/` (CLAUDE.md,
AGENTS.md, README, SETUP, skills, plans, prompt text), runs no pytest and no ruff and gets no
checklist: its ticket is not marked `--user-facing` and closes on the user's word in chat. An
edit to `.claude/agents/*.md` or `.claude/skills/delegated-work/` runs only
`tests/test_agent_definitions.py` (about a second), since those files set models and efforts.

The rule, enforced by the ticket tool (closure guard rule 2, `tickets/ticket_db.py`):

1. The ticket is created `--user-facing` (or marked later with `ticket_update --user-facing`;
   the flag is set-only, like `origin`).
2. The change is not done until a checklist exists — scaffold it with
   `simplex checklist new --feature <slug> --ticket <ID> --covers <paths>`, which writes
   `testing/<YYYY-MM-DD>/NN-<YYYY-MM-DD>_<slug>-manual-tests.md` and records the path on the
   ticket. Its steps are written under the Checklist Authoring Protocol (next section: load the
   `checklist-authoring` skill first). `pending_user_verification` is DENIED until a checklist
   path is recorded.
   `simplex checklist new … --mark-user-facing` sets the ticket's flag in the same call.
3. Park the ticket at `pending_user_verification`; the digest lists it under AWAITING YOUR
   CONFIRMATION with the checklist path (capped at 50 rows; a longer queue ends with
   `…and N more — run simplex ticket list --status pending_user_verification --limit 0`, SIMP-D2-135). Hand the user the path in the
   response once rule 4's pass has put its marks in the runner.
4. **Before the user sees it, the agent runs it** (memory USER-M-D1-022; SIMP-D1-110): load the `checklist-pass`
   skill, run every step an agent sensibly can in a sandbox copy, correct stale step text, and put the results
   into the dashboard checklist runner with `simplex checklist marks <results.json>`. Evidence lives **only in
   the runner's marks**, never as `[agent]` text in the checklist file: the commit guard refuses such a line
   and `simplex checklist audit` and the digest flag it. The pass is done when the runner page shows the marks.
   The user then does the steps left for them in the runner and returns `<name>_reviewed.md` with their marks.
5. Review round, in this fixed order: (a) record the annotations first — what the user found
   about this change is a finding on its ticket (`ticket_update --id <ID> --finding "..."
   --found-by user`), an entirely new bug is its own ticket (Ticket Protocol, SIMP-D2-155);
   (b) `simplex checklist complete <path> --result "<one line>" --tickets <IDs>` appends the
   result to `testing/<date>/00-REVIEW_SUMMARY.md` and moves checklist + `_reviewed` into
   `testing/<date>/completed/`; (c) close the ticket with `--user-confirmed` quoting their
   marks. `done`/`wont_fix` on a user-facing ticket is DENIED without a recorded checklist
   AND the user's quoted marks. The summary is a user-facing digest only — never read it to
   reconstruct state; the queue lives in the ticket DB. `simplex checklist complete` replaces
   shell prompts, home paths and user/host names in pasted evidence with placeholders unless
   `--no-scrub` is passed (SIMP-D2-090).
6. **Declined before anything ships (SIMP-D2-136, user decision 2026-09-27).** The closure
   guard has no exception. Scaffold a one-box decline checklist with
   `simplex checklist new --feature <slug>-declined --ticket <ID>`: it states what was
   proposed and the user's words, and has one box
   `- [ ] D1. I declined <ID>; nothing was built and nothing should be.` with a blank for
   their reason. Park at `pending_user_verification`; when the ticked copy comes back,
   `simplex checklist complete`, then close `--status wont_fix --user-confirmed "<their mark>"`.

**Per-project opt-out (SIMP-L3-025, user decision 2026-10-07).** A `projects.yaml` entry with
`checklists: false` turns this whole section off for that project's tickets: closure guard
rule 2 is skipped, `simplex checklist new` refuses, and the digest drops the pending-checklist
line. Its user-facing work closes on the user's word in chat. Rules 1 and 3 still apply
(a user-reported bug still needs `--user-confirmed`). Only the user decides it; once they have,
the agent adds the line itself to every project the decision covers, never handing the edit back as
a manual step (SIMP-D1-263, user correction 2026-11-17). The brain (simplex_mind) has no such
switch: its Careful work keeps its checklists and its Quick work has none (Modes). Today: the CAD
projects.

Layout: nothing sits flat at `testing/`; `NN-` is the next free two-digit number in the day
folder; screenshots go in `testing/<date>/completed/evidence/` (gitignored). `testing/` is
committed on **develop only** — `git_commit.py merge-master` strips it from every master merge
and `push_guard.py` denies pushing a master that carries it. `git_commit.py commit` stages
`testing/` only on `develop`; on any other branch it prints a Skipping line, and
`--paths testing/...` forces it (SIMP-D2-123). On a project branch the same
rule applies to that project's own `testing/` tree (its ref file may add project rules).

## Checklist Authoring Protocol (MANDATORY)

The 16 rules are in `.claude/skills/checklist-authoring/SKILL.md`, loaded when a checklist is
written (SIMP-D1-219). Before writing or correcting any step of a manual-test
checklist, load the `checklist-authoring` skill. An agent with no Skill tool (the scribe) opens
that file with Read and reads it whole. A checklist written or corrected without it is not done.

- A checklist is built from the **repo's current state**, never from ticket notes or design
  intent, and names the exact command for every step. Every claim needs a source.
- When handing a checklist to the user, do nothing in that turn that uses up state a step reads
  (rule 12; round 18's retire proposal, SIMP-D2-110).
- "Rule 14", "rule 15" and the like, in the scaffold, the skills, tests and memories, are that
  file's numbers. A rule is added or changed in that file only, at the end, never renumbered.
