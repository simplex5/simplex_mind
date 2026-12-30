# 420 Careful mode: delegated work, and Fast mode (being retired)

Rule file 420 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers. The sizes and who
builds and reviews are in AGENTS.md / CLAUDE.md, Delegated Work; the procedure (briefs, review, fix loop, brief
templates) is the `delegated-work` skill. Load it before the first dispatch of a sized ticket.

## When this applies

- A ticket that carries a size (Careful mode). In Quick you build directly and launch no implementer
  and no reviewer; the record rules below still hold for any agent you do launch (a researcher, an
  Explore sweep, the scribe).

## The record

tickets.db and memory.db are the only record, each line written when it happens, never in a batch:

| What happens | Recorded at that moment in |
|---|---|
| An agent is dispatched or resumed (its id, scratch folder, base) | a note on its work ticket |
| A piece is complete | the ticket's status and a note; git has the commits |
| A finding is deferred or parked | a finding on the work ticket, or its own ticket when entirely new |
| A ruling is made for the user | memory.db (`--type decision --ticket <ID>`, with what it costs if wrong) and a ticket note |
| A brief, a report, a diff package, evidence | a file in the scratch folder, named in the ticket note |

- No progress file, ledger or report is ever the record of what is owed or decided.
- The scratch folder is `<repo>/.work/<TICKET-ID>/` in the repo the ticket belongs to, git-ignored there
  (config `work_dir` moves every one under one root). A project whose tools scan the whole tree (tests,
  type checks, lint, a bundler) excludes `.work/`: review papers hold copies of source and test files.

## Launching an agent

- Model and effort are set in `.claude/agents/*.md` (Claude Code), `.hermes/model_map.json` ->
  `.hermes/agents/*.md` (Hermes), and `.agents/model_map.json` (Antigravity CLI). Never pass model
  or effort at launch on Claude Code or Hermes; on Antigravity CLI, exact-pinned roles omit
  `model:` in `.agents/agents/*.md`, advertise `[Antigravity Model: <name>]` in their
  description, and pass that exact `Model` on `invoke_subagent` (enforced by
  `antigravity_hooks.py`). A hook refuses a launch that breaks these rules, or a launch of an agent
  type with no definition file (`Explore`, `Plan`, `claude-code-guide`, `browser` and
  `image-generator` excepted). A launch that names no type counts as `general-purpose`.
- Effort, every model: never `xhigh` or `max`, except the manual-only Antigravity Fable-equivalent
  roles `agent-smith` and `neo` (`Gemini Neon (XHigh)`; `neo-low` is `Gemini Neon (Low)`). Haiku
  never below `high`, except the `price-checker` agent
  at `low`. A headless CLI run names both model and effort (e.g. `claude -p --model opus --effort low`,
  `agy -p --model ... --effort low`, or `hermes chat --query-file - --oneshot -Q --reasoning low`);
  another mechanical headless check may run at high effort on a fast model.
- Mechanical work, record-keeping and document edits go to the `scribe`.
- An agent whose tools hold Write without Edit (a reviewer, and most project seats) can write files only
  under `.work/`: the agent guard refuses a Write-tool call anywhere else (on Hermes,
  `hermes_bridge/write_boundary_adapter.py` enforces the same `.work/`-only `write_file`/`patch`
  boundary). A seat that must leave a record elsewhere drafts it under `.work/` and places it with a
  command of its project that checks it. A brief that asks such an agent for a file outside `.work/`
  names that command.
- **Antigravity-only `trinity` sparring partner (`simplex trinity`, `.agents/custom/trinity.md`):**
  runs read-only (`--mode plan`) on `Claude Opus 5.5 (High)` via `agy_trinity.py`, launched only when
  the user asks for `trinity` by name (directly or in a multi-turn `neo` <-> `trinity` discussion
  saved under `<repo>/.work/<ID>/discussions/`). Never placed in `.claude/agents/` or `.hermes/agents/`.
- Before any brief, give the ticket its size with `ticket_update.py --size S|M|L` and a one-line reason.
  The size picks the agent variant, and the variant carries the model. The agent guard refuses a sized
  agent whose ticket has no size, a size its variant does not serve, or no ticket named.
- The brain's code is built by `implementer-<size>`. A project's code goes to the implementer its
  manifest defines (generated as `<project>--<name>`, with `-s/-m/-l` variants when its role file declares
  sizes), else to `project-implementer-<size>`. Only when no available implementer has the tools the work
  needs does the orchestrator build the piece and its fixes; on M and L the review still goes to a
  separate agent.

## Pieces, reports, fix rounds

- Strict sequence: no piece starts until the previous one is built, reviewed when its size calls for it,
  fixed and committed, in any repo or worktree. Each brief names the earlier pieces' commits, reports and
  diffs, and the implementer reads them before building.
- An agent writes its full report to the path its brief names and replies in 15 lines or fewer. Open
  the file when something looks off, and always for a review: check each Critical and Important finding
  against what it cites and rule it (fix, accepted limit, own ticket, rejected) before any fix round.
  The reviewer's grade alone never starts one.
- Fix rounds stop after 2 per review; each re-check goes to `rechecker`.
- Tests: the implementer runs the focused files while it works and the whole suite once at the end of
  its piece. The orchestrator runs the whole suite once before a push (`simplex ci` for the brain), not
  again after a commit when nothing changed since a passing full run, and never for a docs-only change
  (rule 410).

## Between pieces

- When a piece is complete, write a note starting `HAND-OVER:` on its ticket: what is done, what is next,
  the last dispatch. When the context is large, stop there and ask the user to `/clear`.
- The next session's digest shows the newest such note as `RESUME: <ID> (<title>), noted <UTC time>:
  <note>`: from open, in-progress, blocked and parked tickets only, the first 300 characters, for 7 days.
  So the note goes on the ticket that still carries work, and the resumed session reads that ticket's
  notes before anything else.
- `simplex agents` lists agent launches (7 days by default); `simplex cost` shows what a session or a
  ticket cost in tokens.

## Fast mode (being retired)

- Not used for new work: Quick replaced it, and no `fast:` prefix is typed. Its code is removed by
  SIMP-D2-208; until then a ticket may still carry a fast mark (`--fast <sha>`). The agent guard refuses a
  `prototyper` on a ticket without the mark.
- The user asks for a change to an existing fast build: resume the same `prototyper`; it stays fast.
- A ticket with a fast mark cannot close `done` (rule 220, guard rule 4). Hardening it follows the
  `delegated-work` skill, section 7: size M or L, the size's reviewer reads the whole fast diff, the
  size's implementer fixes and adds the missing tests in the worktree, `rechecker`, at most 2 rounds; then
  the full suite, `--user-facing` and the checklist when it is, merge the fast branch, remove the
  worktree, `--fast none`.
- Dropping one: `git -C <repo> worktree remove --force <worktree>`, `git -C <repo> branch -D
  fast/<ID>-<slug>`, then close the ticket `wont_fix` with the user's words.
- `simplex ticket list --fast` and the digest's `FAST (unchecked):` line show what is still unchecked.
