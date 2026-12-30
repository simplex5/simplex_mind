# Database Architecture

Five kinds of SQLite database power simplex_mind's persistence layer: the memory stores (one `memory.db` per scope, §1),
`tickets.db` (one per project + a brain fallback), `conversation_history.db`,
`hooks.db` (§4 — hook-layer session state + event log, verification evidence and the agent launch log), and
`file_index.db` (§11 — local per-file tracked repo index with roles, critical-word tags, summaries, chains, and audit hits).
Non-DB state also lives under `database/`: `backups/` snapshots (§6), the distiller candidate queue (§7), `config.json` (§8, local
onboarding state), the memory retire-sweep queue (§9) and the file sweep's queue (§10) — all local, none committed.
The one committed file under `database/` besides this document and the memory notes is the file sweep's
`file_keep.json` (§10); the file archive lives outside the repo (§10).
Other local files there: `generated.json` (what `simplex project use` generated, docs/project-layer-spec.md), `ci/` (the records `simplex ci` saves), `office_state.json` (while the agent office runs), and under `memory/` the tree upkeep's `memory_tree_state.json`, `eval/` (`simplex memory eval`), `battery/` (the copies `simplex memory battery snapshot` makes), and `archive/` and `split-work/` (left by `simplex memory split`).
Also local and uncommitted: daily logs `database/memory/logs/YYYY-MM-DD.md` (memory_write) and
journals under `logs/` (`conversation_ingest.log` via `--log`, `distiller.log`,
`memory_sweep.log`).
`simplex bench` writes nothing under `database/`: its sandboxes and report live in
`<system temp>/simplex-bench/`. `simplex review-package` writes nothing under `database/` either: its diff files go to the per-ticket scratch folder `<repo>/.work/<TICKET-ID>/` of the ticket's own checkout, which git ignores (config key `work_dir`, §8).

**Schema versioning (SIMP-L1-031):** the three persistent DB modules — `memory_db.py`
(migrations 1–8), `ticket_db.py` (1–7), `conversation_db.py` (1–5) — declare an ordered
`MIGRATIONS` list applied by `_common.run_migrations()`, gated by SQLite's
`PRAGMA user_version`. Migration 1 is always the idempotent base schema, so
pre-versioning databases replay it as a no-op and then advance. To evolve a schema:
append `(N+1, migration_fn)` to the module's `MIGRATIONS` — never edit an existing
migration that has shipped. (`hook_state.py` and `file_index.py` are the exceptions: `hooks.db` and `file_index.db` apply idempotent schemas without `user_version` — both are regenerable local state, and `file_index.sync_index()` self-heals a corrupt or partial-schema DB by rebuilding it cleanly.)

---

## 1. `database/memory/memory.db`

Since SIMP-D1-180 each scope has its own store with this schema: a project's `<project>/database/memory.db`, simplex_mind's `database/memory.db`, `you`'s `database/memory/you.db`, an unregistered scope's `database/memory/scopes/<scope>.db`. Before `simplex memory split --apply` every scope is in the one combined file named in this heading. Migration v7 made `id` TEXT (`<PREFIX>-M-<MACHINE>-NNN`) with `old_id INTEGER UNIQUE` holding the number a row had before, and added `memory_counter (prefix TEXT PRIMARY KEY, next_num INTEGER NOT NULL)`; `memory_node_links.entry_id` and `memory_access_log.memory_id` are TEXT. Node ids stay integer per store; nodes are matched across stores by `path`.

Managed by `src/utils/agent_skills/memory/memory_db.py`.

### Tables

| Table | Purpose |
|-------|---------|
| `memory_entries` | Long-term facts, insights, preferences, events, tasks, relationships |
| `daily_logs` | Per-day summaries and raw logs (date-keyed) |
| `memory_access_log` | Analytics trail — which entries were read/searched/updated, or injected by the memory-recall hook (`access_type = 'reference'`, SIMP-D2-072) |
| `memory_nodes` | Context nodes of the memory tree (migration v6, SIMP-L3-028) |
| `node_keywords` | Abstraction terms per node, one row per (node, term, source) (v6) |
| `memory_node_links` | Which memory hangs under which node; a memory can sit under several (v6) |
| `memory_counter` | The next number per id prefix for text memory ids (`prefix`, `next_num`; v7, SIMP-D1-180) |

`memory_access_log` columns: `id`, `memory_id` (FK), `access_type` (`read`/`search`/`update`/`reference`), `query`, `accessed_at`, `session_id`. Migration v5 (SIMP-D1-064) rebuilds this table on databases where migration 2's rename had left its foreign key pointing at `memory_entries_old`; rows are kept, and it is a no-op on a healthy DB.

### `memory_entries` columns

| Column | Type | Notes |
|--------|------|-------|
| `id` | TEXT PK | `<PREFIX>-M-<MACHINE>-NNN` (`SIMP-M-D1-217`; `USER-M-..` for `you`), minted from `memory_counter` (migration v7, SIMP-D1-180; an integer before) |
| `old_id` | INTEGER UNIQUE | The number the row had before v7, NULL on rows written since; `memory_db.resolve_id` still resolves it on the computer that wrote it |
| `type` | TEXT | `fact`, `preference`, `event`, `insight`, `task`, `relationship`, `decision` — enforced by a CHECK constraint. (`note` is accepted by `memory_write.py` but is daily-log-only; `memory_db.py` rejects it from the DB) |
| `content` | TEXT | Free-text entry |
| `content_hash` | TEXT UNIQUE | Dedup key (SHA of content) |
| `source` | TEXT | `user`, `inferred`, `session`, `external`, `system` |
| `confidence` | REAL | 0.0–1.0 (default 1.0) |
| `importance` | INTEGER | 1–10 (default 5) |
| `created_at` | DATETIME | Auto-set |
| `updated_at` | DATETIME | Auto-set |
| `last_accessed` | DATETIME | Updated on read and on memory-recall injection |
| `access_count` | INTEGER | Incremented on read and on memory-recall injection |
| `embedding` | BLOB | Optional vector (for semantic search) |
| `embedding_model` | TEXT | Model used for embedding |
| `tags` | TEXT | JSON array of string tags. Reserved convention: `project:<name>` is auto-appended by `memory_write.py` when a project is active and queried by `protocol_gate.py` to scope the memory cadence per project |
| `context` | TEXT | Free-text context (e.g. run_id) |
| `expires_at` | DATETIME | Optional expiry — enforced by the shared `scope_predicate()` on every read path (SIMP-D2-037) |
| `is_active` | INTEGER | Soft-delete flag |
| `scope` | TEXT | a project name, `simplex_mind` or `you` (migration v8 split `'global'` by the `kind:you` tag: `you`, every other row `simplex_mind`) (migration v3, backfilled from `project:<name>` tags). Listings (`memory_read.py`, the digest, MEMORY.md) default to the session's scope plus `you`, recall and search read every scope, and `--all-projects` widens a listing to every scope (SIMP-D2-037, SIMP-D1-180) |
| `provenance` | TEXT | Who wrote the entry: `'agent'` (default), `'user'`, `'distiller'`, … (SIMP-D2-037/046) |
| `superseded_by` | TEXT | Id of the entry that replaced this one (migration v4, SIMP-D2-093 — MemPalace KG `supersede()` adopted). Set by `supersede_entry()` in the same transaction that closes this row (`is_active = 0`, `expires_at = now` as its validity end), so every reader's `scope_predicate()` hides it while `entry_chain()` can still walk the lineage. Nullable; indexed |
| `authored_at` | DATETIME | When the fact was decided, as opposed to `created_at` (when it was filed); backfilled from `created_at` (v4). Set by `memory_write --authored`, and by the distiller to the session's `first_message_at`. Recency in the digest, `get_recent` and the recall tie-break reads `COALESCE(authored_at, created_at)`; protocol_gate's cadence deliberately keeps `created_at` (last *write*) |

Retired rows (`retire_entry()`, `simplex memory retire`) are closed the same way without a successor and carry `retired <date>: <reason>` in `context`. Nothing is deleted; `memory_read --id` shows the chain.

### Memory tree (migration v6, SIMP-L3-028)

Migration v6 only adds the three tables and their indexes (`memory_nodes(scope, parent_path)`, `node_keywords(term)`, `memory_node_links(node_id)`); `memory_entries` keeps every row, column and value. Managed by `memory_tree.py`; the memory-recall hook walks the tree with the prompt's terms (SIMP-L3-033).

`memory_nodes` columns: `id`, `path` (UNIQUE, `<scope>/<context>/<sub-context>`: segments below the scope `[a-z0-9]+(-[a-z0-9]+)*`, at most 3 levels below the root), `scope` (the first segment: a project name as registered in `projects.yaml`, `simplex_mind` or `you`; `'global'` before migration v8), `parent_path` (NULL for a scope root, whose path is the scope itself and which is created on first use), `name` (display name; default the last segment with `-` as spaces), `description`, `embedding` / `embedding_model` (the vector of `"<name>. <description>"`; NULL when no backend is available), `is_active` (0 once merged into another node — nodes are never deleted), `created_at`, `updated_at`.

`node_keywords` columns: `node_id`, `term` (`memory_tree.normalize_term` form), `weight`, `source` (`name` 1.0, `description` 0.7, `member` up to 0.6 — the 12 most distinctive tf × idf terms of the node's active linked memories against the active memories of its scope plus global; `miss` and `manual`), `created_at`. Primary key (`node_id`, `term`, `source`): a rebuild replaces the `name`/`description`/`member` rows and keeps `miss`/`manual`; readers take `MAX(weight)` per (node, term). A link, unlink or merge rebuilds the node; `retire_entry`, `restore_entry`, `supersede_entry` (the old entry), `delete_entry` and an `update_entry` of content, `is_active` or scope rebuild every node the entry hangs under, fail-open; a hard `delete_entry` removes the entry's links in its own transaction, and `update_entry` refuses a scope change that would leave the entry under a node of another scope.

`memory_node_links` columns: `entry_id`, `node_id`, `source` (`write`, `backfill`, `miss`, `manual`), `created_at`. Primary key (`entry_id`, `node_id`). A memory links only under a node of its own scope (each scope's nodes live in that scope's store, SIMP-D1-180); moves and merges stay within one scope.

### Writers

- `memory_write.py` — manual writes via CLI (`--supersedes`, `--authored` — SIMP-D2-093); near-duplicate guard before every plain write (SIMP-D2-094: coverage ≥ 0.85 on a visible entry refuses and names `--supersedes`/`--allow-duplicate`, ≥ 0.6 warns; outcomes in hooks.db `memory_write`/`dup`)
- `memory_retire.py` — `simplex memory retire <ID> --reason` closes an entry without a successor (SIMP-D2-093)
- `memory_restore.py` — `simplex memory restore <ID> --reason` reverses a retirement (`is_active = 1`, `expires_at` cleared; refused on active or superseded rows — SIMP-D2-103)
- `memory_set_importance.py` — `simplex memory set-importance <ID> <1-10> [--reason]` updates an active entry's `importance` in place without rewriting content or embeddings (SIMP-D2-285)
- `memory_sweep.py` — weekly cron; `--approve` calls `retire_entry()` for user-approved candidates (SIMP-D2-102), otherwise read-only
- `memory_recall.py` (hook) — the only hook write: bumps `last_accessed`/`access_count` and appends `memory_access_log`
- `distiller.py` — `--approve` inserts candidates with `provenance='distiller'` and `authored_at` = the session's first message
- `embed_memory.py` — `store_embedding()` fills `embedding`/`embedding_model` (local fastembed `BAAI/bge-small-en-v1.5`, 384-dim; OpenAI fallback); `memory_write.py` auto-embeds each new entry
- `memory_write.py --sync <date>` — `sync_log_to_db()` upserts `daily_logs`
- `memory_tree.py` — `memory_nodes`, `node_keywords`, `memory_node_links` (`simplex memory tree add/move/merge/link/unlink`); `memory_write.py --path <node>` links a new entry (source `write`), a `--supersedes` write inherits the old entry's links, and any other write on a built tree is filed by `memory_tree.file_auto` (source `write`, SIMP-D1-147); `memory_tree_backfill.maintain` (the weekly upkeep in `memory_sweep.py`) adds nodes and links, and its grow step moves links out of `<scope>/unsorted` (link under the new node first, then unlink); memory_entries is never written

### Readers

- `memory_read.py` — manual dump (MEMORY.md + daily logs + optional DB entries); `--id` prints one entry with its supersede chain
- `hybrid_search.py` — semantic + keyword search across entries
- `semantic_search.py`
- `memory_recall.py` (hook), `session_digest.py` (Recent Decisions by `authored_at`), `protocol_gate.py` (cadence via `MAX(created_at)`), `memory_sweep.py` (candidate scan), `memory_sync.py` (AUTO-SYNC block)
- `agent_bench.py` (leak-guard fingerprint)
- `memory_tree_cli.py` (`simplex memory tree show/keywords`), `memory_write.py` (`FILED under <path> (auto, …)` from `memory_tree.file_auto`), `simplex memory tree maintain`

---

## 2. Ticket databases — per project

Managed by `src/utils/agent_skills/tickets/ticket_db.py`, routed via `project_resolver.py`.
Migration 2 (SIMP-D2-063) rebuilds the table to add `origin`/`split_from` and the
`pending_user_verification` status; the rebuild runs inside one `BEGIN IMMEDIATE`
transaction with a row-presence assertion (SIMP-D2-070), so an interrupted copy rolls back
to the intact v1 table instead of stranding rows in `tickets_old`. Migration 3 (SIMP-D2-080)
adds `user_facing` and `checklist` (plain `ALTER TABLE ... ADD COLUMN`). Migration 4
(SIMP-D2-155) adds the `ticket_findings` table, `subject` / `epic` / `merged_into` and the
`merged` status. The status CHECK changes, so the table is rebuilt again — same atomic
pattern (`tickets` → `tickets_v3` → new `tickets` → copy by named column in rowid order →
row-presence assertion → drop), with every state check INSIDE the `BEGIN IMMEDIATE` so two
sessions that both read `user_version 3` cannot rebuild twice. Measured on a 991-ticket DB:
about 33 ms. **Level-3 code on a level-4 file** (a branch that has not merged the change):
it opens, lists, creates and updates without error — `run_migrations` skips what it does
not know, `SELECT *` tolerates the new columns, inserts name theirs. It does not show
findings, does not apply closure-guard rule 3, lists `merged` rows under `--all`, and its
`--status` can re-status a merged ticket (`ticket_merge.py <ID> --undo` on new code repairs
that). Nothing is damaged; the gaps close when the branch merges the change.
Migration 5 (SIMP-D2-157) adds the ticket type `consideration`. The type list is a CHECK on
`ticket_type`, so the table is rebuilt a third time by the same atomic pattern (`tickets` →
`tickets_v4` → new `tickets` → copy by named column in rowid order → row-presence assertion →
drop → indexes recreated), with every state check inside the `BEGIN IMMEDIATE`. No column
changes; `ticket_findings` and `ticket_counter` are not touched. **Level-4 code on a level-5
file** reads, lists, updates, merges and closes a consideration row like any other. It cannot
create one or filter on the type, its digest counts open considerations in `Open: N`, and it
does not apply the subject rule.

**One database per project:** each project registered in `projects.yaml` has its own DB at
`<project_path>/database/tickets.db`, with its own prefix (e.g. `PROJ`) and counter.
simplex_mind's own `database/tickets.db` is the fallback used on `master` / no active project
(prefix `SIMP`). Resolution order: explicit `--target` → prefix inference from ticket ID →
active project (the session's project or the `active_project` setting, else the git branch; `project_resolver.py`) → brain DB. The original shared DB was split into per-project databases
once; the one-time script that did it left the repo on 2026-11-30 (archived outside it).

**Machine-scoped IDs:** ticket DBs and counters are per-machine, so IDs embed the machine's
identifier (`<PREFIX>-<MACHINE>-NNN`, e.g. `SIMP-L1-042` — `L1` = laptop 1, `D1` = desktop 1)
to stay globally unique. `NNN` is zero-padded to a 3-digit minimum, not a fixed width — the
counter keeps counting past 999 (`SIMP-L1-1000`), and all parsing is digit-count-agnostic. The identifier comes from the top-level `machine:` key in the
gitignored `projects.yaml`; minting fails loudly if it is unset. Legacy `PREFIX-NNN` IDs were
converted in place (DBs, memory tags, daily logs) once on each machine; the one-time script left the
repo on 2026-11-30 (archived outside it). Legacy IDs in already-pushed git history are historical
records and are not rewritten.

### Tables (identical schema in every ticket DB)

| Table | Purpose |
|-------|---------|
| `tickets` | Bug/feature/task/improvement/documentation/consideration tracking |
| `ticket_findings` | What was found while a ticket was being worked (SIMP-D2-155) — one row per finding, numbered per ticket |
| `ticket_counter` | Auto-increment counter for the numeric segment of ticket IDs |

### `tickets` columns

| Column | Type | Notes |
|--------|------|-------|
| `id` | TEXT PK | Format: `<PREFIX>-<MACHINE>-NNN` (e.g. `SIMP-L1-042`; prefix + machine id from projects.yaml; `NNN` = 3-digit minimum, grows past 999) |
| `ticket_type` | TEXT | `bug`, `feature`, `task`, `improvement`, `documentation`, `consideration` (v5, SIMP-D2-157: a problem seen on placeholder content that may still apply once real content replaces it; needs a `subject`; never in the `--next` bug order); enforced by a CHECK constraint |
| `status` | TEXT | `open`, `in_progress`, `blocked`, `pending_user_verification` (fix awaiting the user's test — non-terminal), `done`, `wont_fix`, `merged` (v4: set only by `merge_ticket`, never by `--status`; a pointer — hidden from open counts and from `--all`) |
| `priority` | TEXT | `low`, `medium`, `high`, `critical` |
| `title` | TEXT | Short description |
| `description` | TEXT | Full details |
| `project` | TEXT | Project name (default `global`) |
| `how_discovered` | TEXT | Manual or auto-detected |
| `created_at` | TEXT | Auto-set |
| `updated_at` | TEXT | Auto-set |
| `resolved_at` | TEXT | Set when status becomes `done` or `wont_fix`; cleared by any non-terminal status, including `pending_user_verification` |
| `notes` | TEXT | Append-only notes field; a guarded closure appends the user's verbatim confirmation as an audit line |
| `origin` | TEXT | `user_report`, `agent_found`, `checklist_review`, `automated`, or NULL (pre-v2 rows); the CLI requires it for bugs; not update-mutable. Drives the closure guard (SIMP-D2-063) |
| `split_from` | TEXT | The ticket that was being worked when this entirely new bug was found (also set by `promote_finding`); indexed; read by protocol_gate's reframe check |
| `user_facing` | INTEGER | 1 when the change alters what the user runs/reads/sees (migration v3, SIMP-D2-080); set-only. Drives closure-guard rule 2 |
| `checklist` | TEXT | Path of the manual-test checklist (`testing/<date>/NN-<date>_<slug>-manual-tests.md`, validated to exist); required before a user-facing ticket can park at `pending_user_verification` |
| `subject` | TEXT | Group slug for related tickets (kebab-case, ≤ 40 chars, e.g. `mob-combat`); indexed (v4, SIMP-D2-155); required on a `consideration`, where it names the placeholder content the ticket waits on and cannot be cleared (v5) |
| `epic` | TEXT | Id of the ticket in the SAME DB that acts as this one's epic; validated to exist, one level deep (an epic has no epic); indexed (v4) |
| `merged_into` | TEXT | Set with status `merged`: the ticket this one was folded into; indexed (v4) |
| `size` | TEXT | `S`, `M` or `L`, NULL when not set: the size track of delegated work, which picks the agent variants (migration v6, plain `ADD COLUMN`, SIMP-D1-200); `--size` on create/update/list, `Size:` in `ticket_read` |
| `fast_base` | TEXT | The commit a fast build's unchecked code starts from (7 to 40 hex characters, stored lower case), NULL when there is no fast build (migration v7, plain `ADD COLUMN`, SIMP-D1-208). While set: `done` is denied (closure-guard rule 4; `wont_fix` drops the build) and size `S` is refused; setting and clearing each append a note; a mark is never set on a `done`, `wont_fix` or `merged` ticket (clearing is allowed); a merge gives it to an unmarked parent when the child is unfinished, refuses such a merge into a parent sized `S`, and `--undo` clears a mark the parent took that way. `--fast` on create/update/list, `Fast:` in `ticket_read`, `/F` in the list's `Sz` column, a `FAST (unchecked):` digest line |

### `ticket_findings` columns (v4, SIMP-D2-155)

| Column | Type | Notes |
|--------|------|-------|
| `id` | INTEGER PK | Autoincrement |
| `ticket_id` | TEXT | The ticket the finding is on (no FK, like `split_from`); changes when a merge carries the finding to the parent |
| `seq` | INTEGER | Per-ticket number, shown as `F<seq>`; `UNIQUE(ticket_id, seq)` |
| `text` | TEXT | The finding. For a merge finding: `[merged <child>] <title>`, the child's description, and a one-line-per-note digest of its notes |
| `state` | TEXT | `open`, `fixed`, `accepted_limit` (a known limit the user is told about), `wont_fix`, `moved` (promoted to its own ticket, or un-merged) |
| `found_by` | TEXT | Free short text: implementer / reviewer / verifier / user / orchestrator |
| `moved_to` | TEXT | Ticket id the finding became (`promote_finding`) or went back to (`unmerge_ticket`) |
| `merged_ticket` | TEXT | Set on the one finding that IS a merged child ticket; indexed |
| `merged_status` | TEXT | The status that child had when merged — what the closure guard reads to decide whether the parent carries its user-confirmation requirement |
| `moved_from` | TEXT | `<child id> F<n>` on a finding a merge carried over (hops joined with ` > `, newest last) |
| `created_at` / `resolved_at` | TEXT | Auto-set / set when the state leaves `open` |
| `resolution_note` | TEXT | Why it got its outcome; required for `accepted_limit` and `wont_fix`; a reopen keeps the earlier outcome in it |

### Writers

- `ticket_create.py` — manual ticket creation; warns on near-duplicate titles via `find_similar_tickets()` (SIMP-D2-071, advisory)
- `ticket_update.py` → `ticket_db.update_ticket()` — field/status updates; hosts the closure guard: `done`/`wont_fix` on `origin=user_report` (or NULL-origin bug) rows is denied without a `user_confirmed` string; rule 2 (SIMP-D2-080) denies `pending_user_verification` on `user_facing` rows without a recorded `checklist` and `done`/`wont_fix` without checklist + confirmation; rule 4 (SIMP-D1-208) denies `done` while `fast_base` is set (hooks.db reason `fast:unchecked`), and size `S` is refused while it is set; outcomes logged to hooks.db event `closure_guard`; `--type` re-types a ticket (SIMP-D2-157): refused on a merged ticket, a user-reported bug leaves `bug` only with a `user_confirmed` string (hooks.db reason `retype:<type>`), and the write appends the note `Re-typed <old> -> <new>`
- `ticket_update.py` → `add_finding()` / `resolve_finding()` / `promote_finding()` (SIMP-D2-155) — findings on the ticket being worked; closure-guard rule 3 denies `pending_user_verification`/`done`/`wont_fix` while one is `open` (hooks.db reason `findings:open`); `promote_finding` mints an open agent_found bug (user_report when the finding was found by the user) with `split_from` set
- `ticket_merge.py` → `merge_ticket()` / `unmerge_ticket()` — child becomes one finding on the parent and status `merged`; one transaction (`--dry-run` rolls it back); the parent inherits the child's unmet closure requirements
- `checklist_new.py` — records the scaffolded checklist path (`checklist` column) and, with `--mark-user-facing`, the flag
- `memory/memory_write.py --ticket <ID>` — appends a cross-reference note via `ticket_db.append_note`

### Readers

- `ticket_list.py` — list/filter tickets (`--all-projects` iterates every project's DB; `--query` LIKE-searches title+description across all statuses, uncapped; `--next N`, `--subject`, `--epic`, `--group-by subject|epic`, `--epics` — SIMP-D2-155; order is priority, then `created_at`, then rowid)
- `ticket_read.py` — read single ticket by ID, with its findings and merge pointer
- `session_digest.py` — open/in-progress ticket summary at session start (count = uncapped `total`); open bugs by subject and the open-findings summary (SIMP-D2-155); open considerations by subject, left out of the open count (SIMP-D2-157); the `RESUME:` line, read from the newest note starting `HAND-OVER:` on an open, in-progress, blocked or parked ticket (SIMP-D1-079)
- `checklist_new.py` — reads the ticket's `accepted_limit` findings into the scaffold's Known limits section
- `scripts/agy_statusline.sh` / `scripts/statusline.sh` — read-only counts by status; `merged` is not active; open considerations are counted apart (SIMP-D2-157)
- `tickets/pretooluse_gate.py` — read-only: any open/in_progress/pending_user_verification ticket created or touched since session start (SIMP-D2-071/099); session start = the SessionStart stamp in hooks.db (SIMP-D2-108)
- `memory/memory_sweep.py` — read-only `get_ticket()` per cited ticket id for the `closed-ticket` rule (SIMP-D2-102)
- `checklist_audit.py` / `checklist_complete.py` — read ticket status/titles for the checklist staleness report and the review summary
- `memory/protocol_gate.py` — read-only; cadence counts `resolved_at`, the reframe check joins `split_from`/`origin`; the delegation check reads `MAX(created_at)` / `MAX(updated_at)` (also in the DB of a ticket a launch names), and the clear-due check reads tickets resolved since its mark and the ones parked now (both SIMP-D1-079)
- `doctor.py` — `ticket DBs` and `closure-guard schema` checks
- `agent_bench.py` — leak guard fingerprints every registered tickets.db before and after each run

---

## 3. `database/conversation_history.db`

Managed by `src/utils/agent_skills/conversation/conversation_db.py`.

### Tables

| Table | Purpose |
|-------|---------|
| `sessions` | One row per AI CLI session (Antigravity CLI, Claude Code, or Hermes Agent: UUID/id, project, timestamps) + `header` / `keywords` (deterministic, built at ingest — migration v4, SIMP-D2-043) and `summary` / `summary_source` (written by the distiller, SIMP-D2-046) |
| `messages` | Verbatim transcript messages (role, content, timestamp) plus compact tool rows — `kind` = `text` / `tool_use` / `tool_result` (migration v3, SIMP-D2-073) |
| `messages_fts` | FTS5 full-text index over message content |
| `message_usage` | API token counts, one row per transcript record (`uuid`, `session_id`, `timestamp`, `model`, input/output/cache_creation/cache_read tokens). Migration v5 (SIMP-D1-079) adds `message_id` (the API response the record belongs to), `agent_id` / `agent_type` / `ticket` (set on a subagent's rows, NULL on the main session's) and `counted`. A response is written as several records, so one row per (`session_id`, `message_id`) carries `counted = 1` (the record ingested last, which holds the full figure) and every total sums `WHERE counted = 1`. Covers Antigravity CLI `PLANNER_RESPONSE` usage (main sessions and subagents linked via step-0 `SYSTEM_MESSAGE sender=<parent_uuid>`, SIMP-D2-275), Claude Code JSONL usage, and Hermes Agent `state.db` `session_model_usage` (per session + model via `hermes_ingest.py`). Survives CLI transcript cleanup and `conversation_purge.py` by default (`--with-usage` deletes it) |
| `ingest_state` | Per-file byte offsets for incremental ingestion; since migration v4 keyed by (`source_dir`, `file_name`) with a `tail_hash` fingerprint of the bytes before the offset — a rewritten file reparses in full (SIMP-D2-041); legacy rows (`source_dir=''`) are adopted on first lookup; subagent transcripts (`agent-<id>.jsonl`) have their own rows, keyed by their `subagents/` folder (SIMP-D1-079) |
| `distilled_sessions` | Distiller coverage: `session_id`, `distilled_at`, `model`, `candidates_n`, `summary_chars` (SIMP-D2-046; created lazily by distiller.py) |

### `messages` columns

| Column | Type | Notes |
|--------|------|-------|
| `uuid` | TEXT PK | Transcript message uuid; tool rows use `<uuid>#<tool_use id>` |
| `session_id` | TEXT | FK → `sessions` |
| `parent_uuid` | TEXT | Transcript parent; tool rows point at their message |
| `role` | TEXT | `user` or `assistant` — the transcript's own label (tool_use rows are `assistant`, tool_result rows `user`) |
| `kind` | TEXT | `text` (default, every pre-v3 row), `tool_use` (tool name + key inputs such as `command`/`file_path`, ≤ 1,000 chars), `tool_result` (first 500 chars, `ERROR`-labelled when the tool failed) |
| `content` | TEXT | Verbatim text, or the compact tool row |
| `timestamp` | TEXT | ISO-8601 from the transcript |
| `git_branch` | TEXT | Branch at the time |
| `sequence_num` | INTEGER | Order within the session (tool rows interleave with their message) |
| `ingested_at` | TEXT | Ingest time (UTC ISO) |

### Writers

- `conversation_ingest.py` (with `hermes_cli.py` + `hermes_ingest.py`) — parses Antigravity 2.0/CLI/IDE transcripts (`~/.gemini/antigravity{,-cli,-ide}/brain/<id>/.system_generated/logs/transcript_full.jsonl` / `transcript.jsonl`, titles from `annotations/<id>.pbtxt`, SIMP-D2-275, SIMP-D4-016), Claude Code JSONL transcripts (source dirs derived from `projects.yaml`), and Hermes Agent `state.db` (`~/.hermes/state.db` / `$HERMES_HOME/state.db`, opened read-only; `--source claude|hermes|all`); incremental via byte offsets or per-session Hermes watermarks; emits text rows plus `tool_use`/`tool_result` rows (SIMP-D2-073). Triggered by the Stop/session-end hook (`.agents/hooks.json` in Antigravity CLI, `.claude/settings.json` in Claude Code, `~/.hermes/config.yaml` via `hermes_bridge/ingest_adapter.py` in Hermes) after every response or turn, plus an optional 5-minute scheduled job as safety net. Subagent token usage is attributed under the parent session (`agent_id`, `agent_type`, `ticket`): Antigravity subagents link via step-0 `SYSTEM_MESSAGE sender=<parent_uuid>`, and Claude Code subagent transcripts (`<session>/subagents/agent-<id>.jsonl`) are read for usage rows only (SIMP-D1-079); Hermes usage comes from `session_model_usage` per session and model. `--force` re-ingests every file regardless of `ingest_state`, so a session removed with `conversation_purge.py` comes back unless its upstream transcript file was deleted first.
- `conversation_purge.py` — deletes `messages` rows by project/age/session (the `messages_ad`
  trigger keeps `messages_fts` consistent), tombstones `sessions` (`message_count = 0`);
  `--with-usage` additionally deletes `message_usage` + the session rows. `ingest_state`
  untouched — byte offsets prevent purged content from silently re-ingesting, except when a transcript is read from the start again: under `--force`, or when the file was rewritten or shrank since its last ingest. See PRIVACY.md.

### Readers

- `conversation_read.py` — list sessions (`--query` ranks by keyword coverage), session views (header + outline by default; `--full` head+tail truncated; `--query` context windows; `--around` one window), FTS search grouped by session with `--kind`, recent messages, stats incl. per-kind counts, session and subagent transcript file counts, token totals over `counted = 1` rows with the subagents' share and the number of uncounted rows
- `agent_usage.py`: `simplex cost`, tokens per session split into main session and subagents, one session by agent (`--session`), one ticket (`--ticket`); sums `counted = 1` rows of `message_usage`; opens the DB read-only and refuses while `user_version` is below 5 (SIMP-D1-079)
- `memory/distiller.py` — reads quiet undistilled sessions, writes `sessions.summary` + `distilled_sessions` (SIMP-D2-046)
- `memory/recall_eval.py`: `simplex memory eval sample` reads user `text` rows read-only to sample real messages, and `report` reads the agent's own memory lookups after each message (SIMP-D1-155)
- `doctor.py` — `conversation DB`, `ingest freshness` and `db integrity` checks; `ingest freshness` and the session digest share `conversation_ingest.ingest_health()` (read-only, SIMP-D2-147)

---

## 4. `database/hooks.db` — hook session state + event log

Managed by `src/utils/agent_skills/memory/hook_state.py` (SIMP-D2-038). Created **lazily**
on first hook access — not by `init.py`. Applies a raw idempotent schema (no
`user_version`); every access is fail-open so a broken hooks.db can never block a prompt.
Deliberately excluded from `simplex backup` — regenerable runtime state.

### Tables

| Table | Purpose |
|-------|---------|
| `hook_session_state` | Per-(session, hook) JSON state — warn-once flags, throttles; replaces the old per-session temp-JSON files. Columns: `session_id`, `hook`, `state`, `updated_at`, PK(`session_id`,`hook`). The row `hook = 'session'` carries the authoritative `session_start`, stamped by the SessionStart digest (`stamp_session_start`, SIMP-D2-108) and preferred by the ticket-gate and protocol_gate over their lazy stamps. Other shared rows: `ref_file` (how SessionStart delivered the ref file, SIMP-D2-176), `mode` (the session's typed mode, SIMP-D2-207), `user_turn` (`TURN_HOOK`, per-turn marker for `quick_loop_guard`, SIMP-D2-304), `brain_edit` (a brain file edited since the last doctor run), `rule_read:<rule id>` (`RULE_READ_HOOK`, rule files read this session, SIMP-D2-223), `process` (session_id `pid-<CLAUDE_PID>`: one Claude Code tab's project and its waiting switch, SIMP-D2-211), `hermes_project` (one Hermes session's own project, SIMP-D1-260), `agy_project` (`AGY_PROJECT_HOOK`, one Antigravity CLI session's own project or subagent `follow` pointer, SIMP-D1-341), `agy_tab` (`AGY_TAB_HOOK`, per-tab Antigravity project pointer keyed on the interactive `agy` ancestor process so `/clear` and `/resume` preserve the tab's project, SIMP-D1-348), and `memory_audit` (`MEMORY_AUDIT_HOOK`, per-session Memory Audit toggle `{"enabled": bool, "set_at": "<UTC>", "by": "chat|cli"}`, resets naturally on `/clear`, SIMP-D2-285). Rows here are not pruned |
| `hook_events` | Append-only observability log of every hook check outcome. Columns: `id`, `session_id`, `hook`, `check_name`, `outcome`, `reason`, `duration_ms`, `created_at`; two indexes; auto-pruned past `RETENTION_DAYS = 90` |
| `evidence` | Verification evidence (SIMP-D2-042): `id`, `session_id`, `kind` (`edit` / `test` / `lint` / `build` / `commit`; a `commit` row is written when the command runs `git commit` or `git_commit.py commit`, beside any test row of the same command, with `passed = 1` only when the output shows the commit; SIMP-D1-079), `tool`, `passed` (1/0/NULL), `scope` (file suffix — `docs:` prefix for docs-only — or the command), `created_at`; same retention |
| `agent_launches` | One row per subagent launch the agent guard saw (SIMP-D1-079): `id`, `session_id`, `tool_use_id`, `agent_type`, `ticket` (every ticket id the launch's description and prompt name, comma-joined, at most 8), `model` and `effort` (what the agent's definition file sets; NULL for a type that has no file), `outcome` (`launched` / `refused`), `reason` (`definition-file`, `definition-file:no-model` / `:no-effort` / `:no-model,no-effort`, `allow-list`, `own-model` / `own-effort` / `own-model-effort`, `no-definition-file`, `other-project` (a `<project>--` agent of another project), `report-name`, `size-unset`, `size-mismatch`, `size-no-ticket`, `size-ticket-not-found` (SIMP-D1-202), `fast-unset`, `fast-no-ticket`, `fast-ticket-not-found` (SIMP-D1-208)), `description` (first 200 chars), `created_at`; one index (`session_id`, `created_at`); same retention, pruned on each launch write. A resumed agent is not a new launch and gets no row |
| `recall_log` | One row per `memory_recall` decision (SIMP-L3-030) — fired, or skipped on no-match; none for short/command prompts, task notifications, harness prompts or degraded runs: `id`, `session_id`, `prompt_excerpt` (first 2,000 chars), `transcript_path` (from the hook payload), `situation_terms` (JSON `[[term, weight, source], ...]` since SIMP-L3-033: the prompt's terms at 1.0, the last three turns' at 0.6/0.4/0.25 and the tickets in play at 0.5, at most 8 per turn or ticket; older rows hold a plain list of the prompt's signal tokens and replay on the prompt alone), `lit_nodes` (JSON `[[path, strength], ...]`, the 10 brightest memory-tree nodes the walk lit; NULL on rows written before SIMP-L3-033), `injected` (JSON list of the entry ids injected, `[]` on no-match), `scope` (the pool the hook decided against: the active project, else `simplex_mind`; `global` on rows from before SIMP-D1-180; added by an idempotent ALTER on open, NULL on rows written before it), `created_at`; one index (`session_id`, `created_at`); same retention, pruned on each write, except rows a `recall_misses` row points at. `simplex memory miss --at` adds rows built from conversation history (`situation_terms` NULL, `scope` from the message's `git_branch` through projects.yaml). `--eval` replays each row in its scope (a NULL scope is derived from the session's conversation messages, else the current pool with a note) against the entries created by its `created_at` |
| `recall_misses` | One row per memory that should have been shown in a session and was not (SIMP-L3-030): `id`, `session_id`, `recall_log_id` (the prompt that should have shown it; NULL when the session has no row), `entry_id`, `detected_by` (`manual` / `overlap-write`), `refile_state` (`none`), `created_at`; UNIQUE index (`session_id`, `entry_id`); never pruned. Written by `recall_miss.record_miss()` only |
| `memory_audit_reviews` | One row per memory entry reviewed via Memory Audit (SIMP-D2-285): `entry_id` (TEXT PK), `action` (`keep`/`retire`/`move`/`set-importance`/`miss`/`ticket`), `note`, `session_id`, `reviewed_at`; never pruned by retention (same permanence guarantee as `recall_misses`). Written by `hook_state.record_audit_review()` via `memory/memory_audit.py` (`simplex memory audit review`) |

### Writers / Readers

- Writers: `session_digest.py --hook` (session-start stamp, `agy_tab` sync), `protocol_gate.py` (including `TURN_HOOK` and `MEMORY_AUDIT_HOOK` on line-1 `memory audit on|off`), `memory_recall.py`, `tickets/pretooluse_gate.py`, `quick_loop_guard.py`, `push_guard.py`, `pip_guard.py`, `rm_guard.py` (its `invocation` events, and `permission_request` events with `<mode>:<tool>`), `evidence_capture.py` (evidence rows, cumulative `read_file` coverage), `agent_guard.py` (launch rows, its invocation events, its degraded flag), `verification_stop.py`, `doctor_stop.py`, `antigravity_hooks.py` (Antigravity CLI adapter invoking the hooks above, syncing `agy_tab` on root turn 0, and writing subagent `agy_project` `follow` rows), `hermes_bridge/` adapters (Hermes Agent adapters including `delegate_adapter.py`, `write_boundary_adapter.py`, `quick_loop_guard_adapter.py`, `doctor_stop_adapter.py`, `bridge.ensure_project_record`), the project relay (`project_relay/`, hook `project_relay`), `project_resolver.py` (its events), `simplex project use` (`src/simplex_cli/cli.py`: the tab's waiting switch, an Antigravity session's `agy_project`/`agy_tab` rows, and a Hermes session's `hermes_project` record; the digest writes those records at session start), `tickets/ticket_db.py` (closure-guard outcomes), `memory/memory_write.py` (duplicate-guard verdicts, event `memory_write`/`dup`; recall misses through `recall_miss.record_miss`), `memory/memory_recall.py` (`recall_log` rows), `memory/recall_miss.py` (`recall_misses`, and `recall_log` rows for `--at`), `memory/memory_audit.py` (`MEMORY_AUDIT_HOOK` via `simplex memory audit on|off`, and `memory_audit_reviews` via `simplex memory audit review`)
- Readers: `doctor.py` (`hook events` degraded-outcome scan, `tab project`, `agy tab anchor`, and `db integrity` checks), `verification_stop.py` (evidence), `quick_loop_guard.py` (`TURN_HOOK`, `MODE_HOOK`, `evidence`), `scripts/agy_statusline.sh` (`agy_project`, `agy_tab`, `session` stamps), `agent_usage.py` (`simplex agents`, read-only), `memory_recall.py --explain --eval` (`recall_log`, `recall_misses`, read-only) and live `memory_recall.py` (`MEMORY_AUDIT_HOOK`, `memory_audit_reviews` for live audit injection), `memory/recall_eval.py` (`recall_log` and session stamps to set each sampled message's scope, read-only), `memory/memory_audit.py` (`MEMORY_AUDIT_HOOK`, `memory_audit_reviews`, `recall_log`, `hook_events` — read-only for `status`/`tally`/`next`/`last`), `protocol_gate.py` (`agent_launches` for its delegation check, `commit` evidence for its clear-due check, `MEMORY_AUDIT_HOOK` and `memory_audit_reviews` via `memory_audit.unreviewed_tally`), same hooks for their own state

The memory recall hook logs every invocation as `hook = memory_recall`, `check_name = invocation`, outcome `fired`/`skipped`/`degraded`; skip reasons include `short-or-command-prompt`, `task-notification` (SIMP-D2-020), `harness-prompt` (SIMP-D2-133, SIMP-D2-148), `no-match`. The agent guard logs `hook = agent_guard`, `check_name = invocation`: `fired` when it refuses, `skipped` otherwise, with reason `launch:<type>:<reason>` or `write:<type>:<reason>`, `ungated-tool` or `main-session`.

---

## Known Limitations

- Daily log sync between disk files and the `daily_logs` table is manual (`memory_write.py --sync <date>` → `sync_log_to_db()`)
- Embedding/semantic search returns empty results if embeddings were never generated
- `MEMORY.md` on disk is the primary curated memory; the DB holds structured/searchable entries
- `conversation_purge.py` is irreversible — take a `simplex backup` snapshot first if in doubt

---

## 6. `database/backups/` — local DB snapshots

`simplex backup` (`src/utils/agent_skills/backup_db.py`) copies every memory store that exists (the combined memory.db, `you.db`, simplex_mind's and each project's), every ticket DB
(brain + per-project), and conversation_history.db into a timestamped
`database/backups/<YYYYMMDD-HHMMSSZ>/` directory using SQLite's online backup API —
consistent even while hooks/cron hold the DBs open. Gitignored via `database/*`; delete old
snapshot dirs freely (see PRIVACY.md — backups are part of the data-removal story).

Related: `simplex history purge` deletes transcript rows from conversation_history.db
(messages + FTS via trigger, sessions tombstoned) while preserving `message_usage` by
default — token accounting is designed to outlive transcript cleanup.

## 7. `database/memory/distiller_state.json` — pending memory candidates

Written by `memory/distiller.py` (SIMP-D2-046), gitignored. `{pending: [{id, session_id,
branch, scope, content, type, importance, tags, dup_hint, queued_at}], applied: [...],
rejected: [...]}`. Nothing in `pending` is memory until `--approve <id>` writes it through
`memory_db.add_entry(provenance='distiller')`. Surfaced by `session_digest.py` and
`protocol_gate.py`. Applied rows gain `applied_at` and `memory_id`, rejected rows
`rejected_at`. Journal: `logs/distiller.log`.

## 8. `database/config.json` — local onboarding/config state

Written by `init.py` (flag args merge into it; `--mark-onboarded` sets
`"onboarding_complete": true`). **Never committed** — it was untracked in SIMP-D2-021
precisely because a committed `onboarding_complete: true` made every fresh clone skip
SETUP.md onboarding. Its presence/absence drives `doctor.classify_onboarding()`:
present+true = onboarded; missing with no local state = fresh clone (run onboarding);
missing but databases exist = lost config (run `init.py --mark-onboarded`, never
re-onboard). Also holds user-supplied project metadata (name, description, tech stack,
ticket prefix) — see PRIVACY.md.
`active_project` is the project new sessions start on; `simplex project use <name>` writes it and `--clear` removes it.
Optional keys are set by hand and read by tools; `init.py` merges into the file and leaves
them alone: `work_dir` (root of the per-ticket scratch folders `simplex review-package` writes
and the agent guard keeps report-only agents' writes in; default `<repo>/.work/` of the ticket's own checkout),
`archive_dir` (where the file sweep's archive lives, §10; default `simplex_archive` beside the checkout),
`clear_context_tokens` (the context size from which the protocol gate's clear demand counts a
context as large; a positive whole number, default 500,000), `private_names` (terms refused by
`git_commit.py commit` so sensitive local names never reach the repo), `headless_backend` (preferred
headless CLI backend `auto|claude|agy|hermes|codex` for manual spending tools, SIMP-D1-331), and
`quick_failure_threshold` (consecutive failures of the same check in one Quick-mode turn before
`quick_loop_guard` blocks edits; default 3, SIMP-D2-304).

## 9. `database/memory/memory_sweep_state.json` — pending retire candidates

Written by `memory/memory_sweep.py` (SIMP-D2-102), gitignored. `{last_run, last_run_summary,
last_run_error, pending: [{id, rule, reason, type, importance, scope, authored, snippet,
queued_at}], applied: [... approved_at, retire_result], rejected: [{id, rule, …, rejected_at}]}`. The
weekly cron fills `pending` from deterministic rules (`closed-ticket`, `duplicate-of`,
`stale-event`; cap 20; a rejected `(id, rule)` pair is never re-proposed). Nothing is retired
until `--approve <id|all>` calls `memory_db.retire_entry()`; every entry point first drops
pending ids that were superseded or retired by hand (SIMP-D2-106). Surfaced by
`session_digest.py` (`## Memory Sweep`), `protocol_gate.py` (once per session) and `doctor.py`
(`memory sweep` check: WARN never run, FAIL when `last_run_error` is set). Journal:
`logs/memory_sweep.log`. A real run (not `--dry-run`) then runs the file sweep (§10) and journals
one `FILES` line; the digest's `## Memory Sweep` section carries the file sweep's lines too.

## 10. The file sweep: `database/file_sweep_state.json`, `database/file_keep.json` and the archive

Written by `file_sweep.py` (`simplex files`, rule 640). The weekly memory sweep runs it; so does
`simplex files sweep`.

- `database/file_sweep_state.json` (gitignored, local): `{last_run, last_run_summary,
  last_run_error, next_id, pending: [{id, path, rule, why, tracked, queued_at}], applied: [... action,
  resolved_at], rejected: [{path, rule, rejected_at}], local_keep: [{path, reason, review_by}]}`.
  `pending` holds up to 20 files nothing uses (ids F1, F2, …, never reused); `local_keep` holds the
  keeps for untracked paths, which never go into a committed file. Surfaced by `session_digest.py`
  (`FILE SWEEP FAILED`, `PENDING FILE CANDIDATES: N` under `## Memory Sweep`), `protocol_gate.py`
  (once per session) and `doctor.py` (`file sweep` check: OK while neither sweep has run yet, WARN
  never ran once the memory sweep has, or last run over 14 days ago, FAIL when `last_run_error` is set
  or the file is unreadable).
- `database/file_keep.json` (committed): `{version, folders: [{path, reason}], runtime: [patterns],
  keep: [{path, reason, review_by}]}`. Folder rules mark whole folders as used, runtime patterns name
  machine state the scan skips, keep entries hold a tracked file until `review_by`. `git_commit.py
  commit` reads it through `file_sweep.unreached_among` to refuse a new file nothing uses.
- The archive: `simplex_archive/` beside the checkout (`archive_dir` in `config.json`, §8), outside
  the repo and never a git repository. Each dated folder holds moved files at their old repo paths;
  `INDEX.md` lists date, path, file count, rule, reason and commit. Files reach it only by
  `simplex files archive` or `resolve --archive`, copied and hash-checked before the original leaves
  the repo; nothing in it is deleted by any tool.

## 11. `database/file_index.db` — per-file repo index (SIMP-D1-326)

Managed by `src/utils/agent_skills/file_index.py` (opened exclusively via `_common.connect_db`, WAL mode, `PRAGMA foreign_keys=ON`). Local and gitignored; excluded from `simplex backup`. Created lazily by `simplex files sync`, SessionStart (`session_digest.py --hook`), or post-commit (`git_commit.py`). If the file is corrupt or has a partial schema, `sync_index()` unlinks the DB family (`file_index.db`, `-wal`, `-shm`, `-journal`) and rebuilds cleanly from git and `docs/repo_consistency.yaml`.

### Tables

| Table | Purpose |
|-------|---------|
| `index_meta` | Key/value metadata (`schema_version`, `config_hash`, `head_sha`, `last_synced_at`) driving incremental vs config-rebuild syncs |
| `files` | One row per git-tracked file (`path` PK, `role`, `audience`, `content_hash`, `size_bytes`, `line_count`, `is_binary`, `summary`, `summary_source` = `auto`\|`llm`\|`manual`, `indexed_at`, `last_audited_sha`). Upserts use `ON CONFLICT(path) DO UPDATE` so FK cascades never wipe manual/LLM tags |
| `file_tags` | Concept tags per file (`path` FK CASCADE, `tag`, `source` = `auto`\|`llm`\|`manual`, `match_count`, PK `(path, tag, source)`; index on `(tag, path)`). Auto-tags match both repo-relative path and file content against `critical_terms:` in `docs/repo_consistency.yaml`; `manual` tags always survive syncs, and `llm` summaries/tags survive syncs while `content_hash` is unchanged |
| `file_chains` | Expanded concrete `(path, partner, chain_id)` file-chain couplings from `docs/repo_consistency.yaml` (`path` FK CASCADE) |
| `file_audit_hits` | Cached consistency-rule hits per file (`path` FK CASCADE, `rule_id`, `severity`, `line`, `snippet`; indexes on `(severity, path)` and `(rule_id, path)`) |

### Writers / Readers

- Writers: `file_index.py` (`simplex files sync`, `simplex files tag`, and strictly manual on-demand `simplex files summarize` via `headless_llm.py`, gated by rule 320 in `rule_guard.py`; `--dry-run` is read-only and never creates or mutates the DB), `memory/session_digest.py --hook` (fail-open incremental refresh at SessionStart across Antigravity CLI, Claude Code, and Hermes Agent), and `git_commit.py` (fail-open post-commit incremental refresh)
- Readers: `file_index.py` (`simplex files query`, `index_health`, `related_files_for_paths`), `git_commit.py` (pre-commit non-blocking `WARN tag-audit` hints for shared critical tags), and `doctor.py` (`check_file_index` read-only health check prioritizing staleness before cached hits, plus `check_db_integrity` FK + integrity checks whenever the file exists)
