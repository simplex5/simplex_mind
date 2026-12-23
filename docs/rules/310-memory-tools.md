# 310 Memory tools: routing, recall, write, scopes, tree, supersede, retire, search

Rule file 310 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers. How each tool
works inside is in `src/utils/agent_skills/manifest.md` (look it up, do not read it whole).

## Which memory

- Your CLI runtime's own auto-memory or notes feature (e.g. `~/.claude/projects/<dir>/memory/` in
  Claude Code) holds agent-workflow notes only:
  tool quirks, how to operate.
- memory.db, through `memory_write.py`, holds every project fact, decision, user correction, preference
  and shipped system, written when it happens and before any report.
- Test: if you would have to re-read a document to know what was decided, it goes to memory.db first.
- Reports, checklists and summaries are outputs, never state. Never re-read one to rebuild decisions,
  queues or blockers: those live in memory.db and tickets.db.
- The `protocol_gate.py` hook demands a write when this slips (auto-memory used instead, a preference or
  correction not saved, the 5-ticket summary overdue) and raises other demands, for example pending
  queues, drift, an unread ref file, a diagnosis reframe not yet told, agent launches with no ticket
  write since, or a large context after a finished piece. Its demands are not optional. It also
  repeats the reading step (`<reading-step>`, AGENTS.md / CLAUDE.md) on every prompt outside Talk mode.
  `[protocol-gate degraded: <check> failed]`: run `doctor.py`.

## Recall

- Session start runs no memory command: the digest carries recent decisions, and the
  `memory_recall.py` hook injects up to four matching memories per prompt, each once per session,
  shown as `[memory-recall: <id> topic]`.
- Injected memories are recorded background. Check anything that may have changed, and still search
  when the request depends on a past decision the hook did not show.
- It skips the harness's own messages (a finished subagent's `<task-notification>`, the usage-limit
  continuation prompts), prompts under 5 words and slash commands. It never injects an `event` entry
  older than 14 days.
- `simplex memory explain "<prompt>"` replays what recall would choose, read-only.
- A memory that should have been shown and was not is a miss: `simplex memory miss <ID>`.
  `simplex memory explain --eval` replays every logged miss.
- **Memory Audit toggle:** `memory audit on` / `memory audit off` on line 1 (optional `: <prompt>`,
  ALL CAPS ignored) or `simplex memory audit on|off|status` toggles per-session recall diagnosis in
  `hooks.db` (resets on `/clear`, works inside any mode including Talk; markers `[memory-audit: ON]`
  / `[memory-audit: OFF]`).
- While Memory Audit is ON, `protocol_gate.py` injects `<memory-audit-status>` with the live
  unreviewed footer line; `memory_recall.py` overrides silent recall and appends `<memory-audit>`
  (with `recall_log #<id>`, `situation_terms`, `lit_nodes`, scores, and reviewed flags) only when
  memories are admitted, keeping 0-recall turns quiet in the reply body.
- `simplex memory audit last` inspects the session's newest `recall_log` row(s) and `hook_events`
  verdict (hit or zero-recall). Full proposal table and workflow: rule 320.

## Write

```bash
python3 src/utils/agent_skills/memory/memory_write.py --content "..." \
    --type <fact|preference|event|insight|task|relationship|decision> --importance <1-10> --path <group> \
    [--ticket PROJ-L1-042]
```

- `--path <group>` names the memory's group in the memory tree (below). A write without it is refused,
  nothing written, and lists the scope's groups.
- `event` is for something whose value passes: recall drops an event after 14 days and the weekly sweep
  proposes it for retirement after 45. A shipped system, or where a thing lives, is a `fact`. The write
  prints a `NOTE` on every event.
- A preference about how the user works in every project goes to `--scope you`; one written in another
  scope prints a `NOTE`.

- `--type note` goes to the daily log only, never to memory.db, and is never recalled. Use a real type.
- Check that a write landed with `memory_read.py --id <ID>` or a search, never by grepping
  `memory_read.py --format markdown`: the daily log can hold a line the database refused.
- `--authored <DATE>` dates a fact by when it was decided, not when it was filed.

## Scopes and stores

- Every memory has a scope: a project's name, `simplex_mind` (brain development) or `you` (rules about how
  the user works, true everywhere). A write takes the session's scope: the active project, else
  `simplex_mind`. `--scope you` or `--scope <project>` names another; `--scope global` is refused.
- Stores: a project's `<project>/database/memory.db`, simplex_mind's `database/memory.db`, `you` in
  `database/memory/you.db`. Until `simplex memory split --apply` has run on a computer, every scope is
  in the one combined file `database/memory/memory.db`.
- Listings (the digest, MEMORY.md, `memory_read.py --include-db`) show the session's scope plus `you`;
  recall and search read every scope.
- Ids are text: `<PREFIX>-M-<MACHINE>-NNN` (`SIMP-M-..` for simplex_mind, `USER-M-..` for `you`), shown
  without `#`. An old number (`471`) still resolves on the computer that wrote it.

## Supersede, retire, restore

- A fact that replaces an earlier one: `--supersedes <ID>`. The old row closes in the same write. The new
  text must differ from the old: the same words again are refused, nothing written. With no
  `--scope` the new one takes the old one's scope; with `--scope` it may move, except out of a
  `commit_db` project's store into one that is not synced (refused; write it in the project's scope).
- A fact that stopped being true: `simplex memory retire <ID> --reason "..."`.
  `simplex memory restore <ID> --reason "..."` reverses a retire or a supersede. Nothing is deleted;
  `memory_read.py --id <ID>` shows the chain.
- A superseded entry restores only once its successor is not active: retire the successor first.
- Text identical to an entry on file never writes a second row, `--allow-duplicate` included. An
  active twin prints `Nothing new written`; a retired or superseded one is refused with the restore exit.
- Adjusting an active entry's importance: `simplex memory set-importance <ID> <1-10> [--reason "..."] [--json]`
  updates `importance` in place without rewriting `content`, `content_hash`, or `embedding` (optional
  `--reason` appends to `context`), and logs `update` in `memory_access_log`.
- Every plain write is checked against active entries it can see: 0.85 coverage or more is REFUSED, and
  the message names the only exits (`--supersedes <ID>`, `--supersedes <ID> --scope you`,
  `--allow-duplicate`); 0.6 to 0.85 warns and writes.

## The memory tree

- Memories hang under context nodes (`<scope>/<context>/<sub-context>`, at most three levels below the
  scope root). A memory links only under its own scope's nodes.
- **The agent that writes a memory names its group** (`memory_write.py --path <group>`, repeatable,
  checked before the write). Without `--path` the write is refused and prints the scope's groups with
  their descriptions. Pick by what the memory is about, never by which words it shares with a
  description. When no group fits: `--path <scope>/unsorted`, and tell the user which new group you
  would propose; add one only on their word (`simplex memory tree add <scope>/<slug> --desc "..."`).
- No `--path` is needed when the scope has no group yet (the write goes to `<scope>/unsorted`), or
  when the write supersedes a memory already filed in that scope: it inherits that group. `--path` on
  such a write adds a second group, it does not move it; to move a memory: `simplex memory tree link
  <ID> <group>`, then `simplex memory tree unlink <ID> <old group>`.
- A write filed under `<scope>/unsorted` prints a `NOTE` when 3 or more alike memories wait there,
  with their ids: propose a group name for them to the user.
- Writes with nobody to choose (the dashboard, `simplex distill --approve`, the weekly upkeep's file
  step) are still filed by similarity score: best node at 0.60 or more, else `<scope>/unsorted`,
  printed as `FILED under <path> (auto, …)`. About half of those land in an unrelated group.
- The weekly memory sweep does the upkeep (`simplex memory tree maintain` runs it now): files what is
  unplaced and builds a machine's first tree. It adds no group to a built tree: it lists each set of 3
  or more alike memories in `unsorted` as a `WAITING <scope>: <ids> (about: <words>)` line, for an
  agent to propose a name to the user. Nothing is deleted; a merged node is deactivated.
- `simplex memory tree` manages nodes (`show`, `add`, `move`, `merge`, `link`, `unlink`, `keywords`).
  `show`, `keywords`, `draft` and `apply` take `--db <copy>` and refuse the live database.
- `simplex memory battery` replays labelled recall cases under named scoring settings on such a copy, so
  a setting is chosen from a controlled comparison.

## Search and sync

```bash
python3 src/utils/agent_skills/memory/hybrid_search.py --query "..."
python3 src/utils/agent_skills/memory/memory_read.py --id SIMP-M-D1-217      # one entry and its supersede chain
python3 src/utils/agent_skills/memory/memory_sync.py [--dry-run]             # regenerate MEMORY.md from the database
```
