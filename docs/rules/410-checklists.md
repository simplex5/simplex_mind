# 410 Careful mode: user-facing changes ship with a checklist

Rule file 410 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers.

## When this applies

- Careful mode only (AGENTS.md / CLAUDE.md, Modes), in the brain and in every project. A Quick ticket is not marked
  `--user-facing`, gets no checklist and closes on the user's word in chat.
- A change is **user-facing** when it alters what the user runs, reads or sees: `simplex` commands and
  their output, the digest, hook markers, reports and checklists, ticket and memory tool behaviour. Not
  user-facing: internal refactors, tests, hook internals with no visible change. When in doubt it is
  user-facing, unless it is docs-only.
- **Docs-only:** a change to `.md` files only, outside `src/` and `.claude/agents/`, or to files under
  `docs/` or `testing/` (CLAUDE.md, AGENTS.md, README, SETUP, skills, plans, prompt text). It runs no
  pytest and no ruff, gets no checklist, is not `--user-facing`, and closes on the user's word. An edit
  to `.claude/agents/*.md` or `.claude/skills/delegated-work/` runs only `tests/test_agent_definitions.py`.
- A project with `checklists: false` in projects.yaml (rule 120) skips this file: its user-facing work
  closes on the user's word in chat, and `simplex checklist new` refuses. A user-reported bug there still
  needs `--user-confirmed`. The brain has no such switch.

## The steps

The ticket tool enforces them (closure guard rule 2, rule 220).

1. Mark the ticket `--user-facing` at creation or later with `ticket_update.py --user-facing`. The flag
   cannot be removed.
2. Scaffold the checklist: `simplex checklist new --feature <slug> --ticket <ID> --covers <paths>`
   (`--mark-user-facing` sets the flag in the same call). It writes
   `testing/<YYYY-MM-DD>/NN-<YYYY-MM-DD>_<slug>-manual-tests.md` and records the path on the ticket;
   parking is refused until a path is recorded. Write its steps by the Checklist Authoring Protocol
   (below).
3. **Before the user sees it, run it yourself:** load the `checklist-pass` skill, run every step an agent
   sensibly can in a sandbox copy, correct stale step text, and put the results into the dashboard's
   checklist runner with `simplex checklist marks <results.json>`. Evidence lives only in the runner's
   marks, never as `[agent]` text in the checklist file: the commit guard refuses such a line, and
   `simplex checklist audit` and the digest flag it. The pass is done when the runner shows the marks.
4. Park the ticket at `pending_user_verification` and give the user the checklist path. The digest lists
   it under AWAITING YOUR CONFIRMATION with the path. The user does the steps left for them and
   returns `<name>_reviewed.md` with their marks.
5. **The marked checklist comes back**, in this order:
   1. Record what the user found about this change as findings on its ticket
      (`ticket_update.py --id <ID> --finding "..." --found-by user`); an entirely new bug is its own
      ticket (AGENTS.md / CLAUDE.md, Findings and new tickets).
   2. `simplex checklist complete <path> --result "<one line>" --tickets <IDs>`: it adds the result to
      `testing/<date>/00-REVIEW_SUMMARY.md` and moves the checklist and `_reviewed` copy into
      `testing/<date>/completed/`. It replaces shell prompts, home paths and user and host names in
      pasted evidence with placeholders unless `--no-scrub` is passed.
   3. Close the ticket with `--user-confirmed` quoting their marks. The summary is for the user only;
      never read it to rebuild state, which lives in the ticket database.
6. **Declined before anything ships:** the guard has no exception. Scaffold a one-box checklist with
   `simplex checklist new --feature <slug>-declined --ticket <ID>`. It states what was proposed and the
   user's words, and has one box `- [ ] D1. I declined <ID>; nothing was built and nothing should be.`
   with a blank for their reason. Park the ticket; when the ticked copy comes back, run
   `simplex checklist complete`, then close it `--status wont_fix --user-confirmed "<their mark>"`.

## Where checklists live

- Nothing sits flat in `testing/`. `NN-` is the next free two-digit number in the day folder. Screenshots
  go in `testing/<date>/completed/evidence/` (git-ignored).
- `testing/` is committed on `develop` only: `git_commit.py merge-master` strips it from every master
  merge (auto-resolving develop-only `testing/` modify/delete conflicts), and `push_guard.py` refuses
  to push a master that carries it. `git_commit.py commit` stages `testing/` only on `develop`
  (elsewhere it prints a Skipping line, and `--paths testing/...` forces it) and checks newly added
  lines under `testing/` so local `projects.yaml` project names and local home/checkout paths do not
  leak (`~/...` and `<user>`/`<host>` placeholders pass).
- A project's own `testing/` folder follows the same rule; its ref file may add more.

## Checklist Authoring Protocol (MANDATORY)

- The 16 rules are in `.claude/skills/checklist-authoring/SKILL.md`. Load the `checklist-authoring` skill
  before writing or correcting any step of a checklist; an agent with no Skill tool reads that file whole.
  A checklist written or corrected without it is not done.
- Build a checklist from the repo as it is now, never from ticket notes or design intent, with the exact
  command for every step. Every claim has a source.
- In the turn that hands a checklist to the user, do nothing that uses up state a step reads (its rule 12).
- "Rule 14", "rule 15" and the like in the scaffold, skills, tests and memories are that file's numbers.
  A rule is added or changed only in that file, at the end, never renumbered.
