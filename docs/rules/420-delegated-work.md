# 420 Careful mode: delegated work, and Fast mode (being retired)

Rule file 420 of the index in CLAUDE.md. Read it whole before the work it covers.

**This section is Careful mode (Modes): it applies to a ticket that carries a size.** In Quick the
orchestrator builds directly and launches no implementer and no reviewer; the record-keeping table
below still holds for any agent it does launch (a researcher, an Explore sweep, the scribe).

When work is handed to subagents, tickets.db and memory.db are the only record. Each line
is written at the moment it happens, never in a batch at the end:

| What happens | Recorded at that moment in |
|---|---|
| An agent is dispatched or resumed (its id, scratch folder, base) | a note on its work ticket |
| A piece is complete | the ticket's status and a note; git has the commits |
| A finding is deferred or parked | a finding on the work ticket, or its own ticket when entirely new (Ticket Protocol) |
| A ruling is made for the user | memory.db (`--type decision --ticket <ID>`, with what it costs if wrong) and a ticket note |
| A brief, a report, a diff package, evidence | a file in the scratch folder, named in the ticket note |

- **No progress file, ledger or report is ever the record of what is owed or decided.**
  The scratch folder, `<repo>/.work/<TICKET-ID>/` in the repository the ticket belongs to and ignored by git there (config `work_dir` moves every folder under one root; SIMP-D1-088, user decision 2026-10-15), holds papers only. A project whose tools scan the whole tree (tests, type checks, lint, a bundler) excludes `.work/` from them, since review papers hold copies of source and test files.
- **Model and effort are set only in `.claude/agents/*.md`.** A launch never passes its own.
  A hook refuses a launch that does, and a launch of an agent type that has no definition file
  (`Explore`, `Plan` and `claude-code-guide` excepted); a launch that names no type counts as
  `general-purpose`.
  Mechanical work, record-keeping and document edits go to the `scribe`.
- **Effort limits, every model (SIMP-D1-134, user decisions 2026-10-13 and 2026-10-21).** Never
  `xhigh` or `max`; Haiku never below `high`, except the `price-checker` agent at `low` (a pure
  price fetch; SIMP-D1-239, user decision 2026-11-12). A headless `claude -p` run always names both:
  a checklist pass runs `--model opus --effort low`; another mechanical headless check may run
  `--model haiku --effort high`.
- **Test cadence (SIMP-D1-135, user decision 2026-10-21).** The implementer runs the focused
  test files while it works and the whole suite once at the end of its piece. The orchestrator
  runs the whole suite once before a push (for the brain that run is `simplex ci`, which contains it), never again after a commit when nothing changed since
  a passing full run, and never for a docs-only change (User-Facing Changes, above).
- **Reports are files.** An agent writes its full report to the path its brief names and
  replies in at most 15 lines; open the file when something looks off, and always for a review:
  the orchestrator checks each Critical and Important finding against what it cites and rules it
  (fix, accepted limit, own ticket, rejected) before any fix round; the reviewer's grade alone
  never starts one (SIMP-D1-245; the `delegated-work` skill, section 5, step 7).
- **Clear between pieces.** When a piece is complete, write a note starting `HAND-OVER:` on
  its ticket (what is done, what is next, the last dispatch). When the context is large,
  stop there and ask the user to `/clear`. The next session's digest shows the newest such
  note under its Branch line as `RESUME: <ID> (<title>), noted <UTC time>: <note>`. The line
  reads open, in-progress, blocked and parked tickets only, shows the first 300 characters of the note and is
  left out after 7 days, so the note goes on the ticket that still carries work, and the resumed
  session reads that ticket's notes before anything else. `simplex agents` shows the agent
  launches (the last 7 days by default) and `simplex cost` what a session or a ticket cost
  in tokens.
- **Sized to the ticket (SIMP-D1-200, user decisions 2026-11-04).** Before any brief, every
  delegated ticket gets a size with `ticket_update.py --size S|M|L` and a one-line reason:
  **S** (at most 2 files and about 50 changed lines, every change stated exactly, no design
  choice, no schema, guard or security logic) is built by `implementer-s` with no review agent;
  **M** (one coherent change, one repo, at most about 10 files) is built in one go by
  `implementer-m` and reviewed once at the end by `code-reviewer-m`; **L** (anything larger, or
  migrations, several subsystems, more than one repo) is at most 3 pieces built by
  `implementer-l`, reviewed only after a piece a later piece builds on, then once
  as a whole by `code-reviewer-l`. Fix rounds stop after 2 per review; each re-check goes to
  `rechecker`. The size picks the agent variant, and the variant carries the model. The agent
  guard refuses a sized agent's launch whose ticket has no size or a size its variant does not
  serve, or that names no ticket (SIMP-D1-202).
- **Strict sequence.** No piece starts until the previous one is built, reviewed when its size
  calls for it, fixed and committed, in any repo or worktree. Each brief names the earlier pieces'
  commits, reports and diffs, and the implementer reads them before building (no agent works blind
  on what its coworkers built).
- **The procedure** (sizing, briefs with Why / The failure / Who else uses this / Earlier pieces /
  Later pieces / Seen, not touched, the brief self-check, the review with two verdicts, the
  two-round fix loop, the brief templates) is the `delegated-work` skill in `.claude/skills/`.
  Load it before the first dispatch of any delegated ticket. In Careful the brain's own code is built by `implementer-<size>` (SIMP-D1-085); in Quick the orchestrator builds it (Modes). A project's code goes to the
  implementer its manifest defines (generated as `<project>--<name>`, with `-s/-m/-l` variants when
  its role file declares sizes), else to the generic `project-implementer-<size>` (SIMP-D2-177).
  Only when the work needs tools no available implementer has does the orchestrator build the
  piece and its fixes itself. On M and L the reviews stay with a separate agent.

### Fast mode (SIMP-D1-208, user decisions 2026-11-05)

**Being retired (SIMP-D2-208, user decision 2026-11-16): not used for new work. Quick mode replaces
it, and no `fast:` prefix is typed; the text below stands only until its code is removed.**

A `fast:` request is for seeing an idea working quickly; nothing is checked until the user keeps it.
- **Build:** one feature ticket marked `--fast <base sha>` (the working branch's HEAD), not
  `--user-facing` yet (it is marked at hardening, rule 1's "marked later"). A git worktree in the
  ticket's scratch folder on a new branch, never a branch switch of the main checkout (brain or
  project): `git -C <repo> worktree add <repo>/.work/<ID>/tree -b fast/<ID>-<slug> <base sha>`
  (git-ignored, and inside the Read/Edit allow rule of `.claude/settings.json`). One `prototyper`
  (brain) or `project-prototyper` (project) launch with a short prompt (ticket id first in the
  description, what to build, the worktree path, report path); it reports BLOCKED unless that
  folder's branch starts with `fast/<ID>-`. No size, no brief file, no tests, no lint, no review,
  no checklist. The agent guard refuses a prototyper on a ticket without the mark.
- **Hand over:** the orchestrator commits in the worktree with native git (`git -C <worktree>
  commit`, message `fast: ... (<ID>)`; `git_commit.py` works only in the main checkout), parks the ticket at `pending_user_verification`, and tells the user how to
  see it (the prototyper's report says).
- **The user's answer:** "change X" resumes the same prototyper, still fast. "drop it" deletes the
  worktree and the fast branch (`git -C <repo> worktree remove --force <worktree>`, `git -C <repo> branch -D
  fast/<ID>-<slug>`) and closes the ticket `wont_fix` with their words. "keep it" starts the hardening.
- **Hardening (review, then fix):** the `delegated-work` skill, section 7. Size M or L (never S);
  the size's reviewer reads the whole fast diff against the user's confirming words and lists the
  missing tests; the size's implementer fixes and adds them in the worktree; `rechecker`; at most 2
  rounds. Then the full suite, `--user-facing` and the checklist when it is, merge the fast branch
  into the working branch, remove the worktree, `--fast none`, close as usual. A reviewer verdict
  "rebuild" starts with `--fast none --note "Rebuild: <review file>"` and sends it through the
  normal process with the fast branch as the spec.
- `simplex ticket list --fast` and the digest's `FAST (unchecked):` line show what is still unchecked.

(In phase 1 of one project a plugin's git-ignored progress file took 67 rulings and about
25 deferred findings; one decision reached memory.db and the tickets were minted in a batch
at the end. User decision 2026-10-13.)
