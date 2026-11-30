# 310 Memory tools: routing, recall, write, scopes, tree, supersede, search, sync

Rule file 310 of the index in CLAUDE.md. Read it whole before the work it covers.

### Two memory systems — routing rule

Two memory systems exist on this machine and they are not interchangeable. Claude Code's own
harness auto-memory (`~/.claude/projects/<dir>/memory/`, auto-loaded into context each
session) is for **agent-workflow notes only** — tool quirks, behavioral directives, how to
operate. Every **project fact, decision, user correction, preference, and shipped system**
goes to **memory.db via `memory_write.py` at the moment it happens**, before any prose
artifact is produced. Litmus test: *if you would need to re-read a document to know what was
decided, that content belongs in memory.db first and the document second.*

User-facing reports, checklists, and summaries are **outputs, never state** — write them for
the user, then never re-read them to reconstruct decisions, queues, or blockers. That state
lives in memory.db and tickets.db. (Learned 2026-07-26: a session routed its bookkeeping into
a legible report and the harness auto-memory; both felt like recording memory, and the
queryable systems stayed empty for five hours. SIMP-D2-017.)

The `protocol_gate.py` UserPromptSubmit hook enforces this deterministically: it detects
auto-memory-instead-of-memory.db substitution, overdue ticket-cadence summaries, pending
distiller / retire-sweep candidates, an unsurfaced diagnosis reframe
(split-from on a user-reported bug), an oversized ref file not yet read (SIMP-D2-176), ref-file,
branch and setting drift, a user preference or
correction not yet written to memory.db (SIMP-D2-095), three or more agent launches with no
ticket write since, and a piece of work completed in a large context (500,000 tokens, config
`clear_context_tokens`; both SIMP-D1-079), and injects a demand when a condition holds.
Treat its demands as
non-optional. The cadence is scoped per project via the `project:<name>` tags memory_write
auto-appends (global fallback until a project's first tagged write). A
`[protocol-gate degraded: <check> failed]` marker means a gate check itself is broken — that
is a real signal, not noise: run `doctor.py`.

**Session start runs no memory command.** The digest carries the newest decisions and recall
injects matching memories per prompt (Session Start Protocol). `memory_read.py --format markdown`
is a manual dump of MEMORY.md, the whole systems.md and the daily logs of today and yesterday,
every scope (about 87,000 characters on D1 on 2026-11-09); it prints no memory.db entry without
`--include-db`. To check that a write landed, use `memory_read.py --id <ID>` or a search, never
a grep of the dump: the daily log can hold a line the database refused (SIMP-D1-105).

**Automatic recall (SIMP-D2-072):** the `memory_recall.py` UserPromptSubmit hook injects up
to four memory.db entries (about 4,000 characters) chosen by walking the memory tree with the
keywords of the prompt, the last three turns and the tickets in play (every scope: the session's project at full weight, `you` at 0.7, other projects at 0.6, and a project the prompt or the last three turns name, by name or by one of its ticket ids, at full weight;
importance ≥ 6, once per session each); each names its tree path and ticket ids, and memories
not yet sorted into the tree are matched by words and meaning only when no sorted memory
matches well (SIMP-L3-033) with a `[memory-recall: <id> topic]` marker. Treat injected entries as
recorded background, verify anything time-sensitive, and still search explicitly when a
prompt depends on past decisions the hook did not surface. The hook skips background-task
completion notices - a finished subagent's report wrapped
in the `<task-notification>` envelope is not the user's words and no longer spends the
once-per-session budget (SIMP-D2-020; hooks.db logs outcome `skipped`, reason `task-notification`).
It also skips the prompts the harness sends itself - the three usage-limit auto-continuation
wordings ("Your claude.ai usage limit has reset…", "Your claude.ai usage is available again…",
"You can continue now…"; reason `harness-prompt`, SIMP-D2-133, SIMP-D2-148) - and the protocol
gate skips both kinds too, so they count toward none of its prompt windows and a demand that
was due waits for the next real prompt. The memory hook also skips prompts under 5 words and
slash commands, and never injects an `event` entry older than 14 days (`EVENT_MAX_AGE_DAYS`).
`simplex memory explain "<prompt>"` replays its decision read-only.
Every recall decision is logged to hooks.db `recall_log`; a memory that should have been shown
and was not is a miss in `recall_misses`, logged by `simplex memory miss` or automatically when a
memory write overlaps (>= 0.6) an entry not shown that session, and `simplex memory explain --eval`
replays every miss (SIMP-L3-030).

**Write a memory entry:**
```bash
python3 src/utils/agent_skills/memory/memory_write.py \
    --content "..." \
    --type <fact|preference|event|insight|task|relationship|decision> \
    --importance <1-10>
```
(`--type note` is accepted but is daily-log-only — it is NOT persisted to memory.db and
will never be recalled. Use a real type for anything that must survive.)

**Scopes and stores (SIMP-D1-180):** every memory has a scope: a project's name, `simplex_mind`
(brain development, a project like any other) or `you` (rules about how the user works, true
everywhere). A write takes the session's scope: the active project, else `simplex_mind`;
`--scope you` or `--scope <project>` names another; `--scope global` is refused. Each scope lives in
its own SQLite store: a project's at `<project>/database/memory.db` beside its tickets.db,
`simplex_mind`'s at `database/memory.db`, `you` at `database/memory/you.db`. Until
`simplex memory split --apply` has run on a computer, its memories stay in the one combined file
`database/memory/memory.db`, and every tool reads that. Listings (`memory_read.py --include-db`,
the digest, MEMORY.md) show the session's scope plus `you`; recall and search read every scope.

**Write with ticket cross-reference:**
```bash
python3 src/utils/agent_skills/memory/memory_write.py \
    --content "..." --type decision --ticket PROJ-L1-042
```

**Memory tree (SIMP-L3-028):** memories also hang under context nodes
(`project/context/sub-context`, at most three levels below the project root), each node with
abstraction keywords. **Filing is automatic (SIMP-D1-147, user decision 2026-10-21): no person
and no agent sorts memories.** On a built tree every write is filed as it is made: under the best
node below a scope root that scores at least 0.60, else under `<scope>/unsorted`, printing
`FILED under <path> (auto, …)`; `memory_write.py --path <node>` overrides it (repeatable, checked
before the write). A memory links only under its own scope's nodes. The
weekly memory sweep runs the upkeep (`simplex memory tree maintain` runs it now): it files any
memory still unplaced, turns groups of 3 or more alike memories in `unsorted` into new nodes, and
builds a machine's first tree on its own: `memory_tree.TREE_BUILD_READY` is set (SIMP-D1-172), and
live recall scores at the recall battery's V6 setting: the meaning tree's V3 at floor 0.55
(SIMP-D1-092), where one word alone no longer lights a node (SIMP-D1-173). `simplex memory tree` manages nodes;
nothing is deleted (a merged node is deactivated). `simplex memory tree draft` / `apply <file>` are
the build's two halves, kept for a copy of memory.db.
`show`, `keywords`, `draft` and `apply` take `--db <copy>` to work on a copy of memory.db and refuse
the live one; `simplex memory battery` replays frozen labelled cases under named scoring settings
(`RecallConfig`) on such a copy, so a setting is chosen from a controlled comparison (SIMP-D1-098).

**Supersede, retire, duplicate guard (SIMP-D2-093/094):** a fact that replaces an earlier
entry is written with `--supersedes <ID>` — the old row is closed in the same transaction
(`is_active = 0`, `superseded_by` link). With no `--scope` the new entry takes the old one's scope; with `--scope` it can move to another scope, and the link still points across, except out of a
`commit_db` project's store into a store that is not synced (refused: it would vanish on the other
computer; write the new fact in the project's scope). A fact that
simply stopped being true is closed with `simplex memory retire <ID> --reason "..."`;
`simplex memory restore <ID> --reason "..."` reverses either. Nothing is ever deleted;
`memory_read.py --id <ID>` shows the chain. Ids are text, `<PREFIX>-M-<MACHINE>-NNN` (`TBOT-M-D1-012`; `USER-M-..` for `you`, `SIMP-M-..` for simplex_mind), shown without `#`; an old number (`471`, `#471`) still resolves on the computer that wrote it. Every plain write is scored against the existing
active entries first: ≥ 0.85 coverage on an entry the new one can see is REFUSED and the
message names the only exits (`--supersedes <ID>`, `--supersedes <ID> --scope you`,
`--allow-duplicate`); 0.6–0.85 warns and proceeds. `--authored <DATE>` dates a fact by when it
was decided rather than when it was filed.

**Search memory:**
```bash
python3 src/utils/agent_skills/memory/hybrid_search.py --query "..."
python3 src/utils/agent_skills/memory/memory_read.py --id SIMP-M-D1-217   # one entry with its supersede chain (an old 217 also works)
```

**Sync MEMORY.md from database:**
```bash
python3 src/utils/agent_skills/memory/memory_sync.py          # regenerate
python3 src/utils/agent_skills/memory/memory_sync.py --dry-run # preview
```
