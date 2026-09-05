# agent_skills/ — Skills Manifest

All tools agents and humans invoke — by script path (canonical, always works) or via the
installed `simplex` CLI. CI (`.github/workflows/ci.yml`) runs `ruff` + `pytest` on every
push: a new tool needs a test.

---

## Core Tools

| Tool | File | Description |
|------|------|-------------|
| Token Tracker | `track_tokens.py` | Appends call objects to metrics JSON (optional — consumed by a user-side statusline script outside this repo) |
| Git Operations | `git_commit.py` | Init, status, commit, diff for framework files |
| Initializer | `init.py` | Creates full project scaffold (idempotent); `--mark-onboarded` re-marks onboarding after the config-untracking migration |
| Doctor | `doctor.py` | Health validation for the whole brain: 14 checks (onboarding, projects.yaml, ticket DBs, closure-guard schema, memory DB, conversation DB, subconscious index, autotune, venv, hooks, hook events, db integrity, git identity, branch mapping) with per-check remediation; `--status` compact page, `--json` machine-readable, exit 1 when degraded; exports `classify_onboarding()` (fresh clone vs lost config), reused by session_digest |
| Backup | `backup_db.py` | `simplex backup` — SQLite online-backup of memory.db, all tickets DBs, conversation_history.db to timestamped `database/backups/<UTC>/` (gitignored); safe while DBs are in use |
| simplex CLI | `../../simplex_cli/cli.py` | Installed `simplex` command (`pip install -e .`) — thin dispatcher over these tools: ticket/memory/history/digest/doctor/status/backup + `project use` (git-checkout wrapper). Script paths stay canonical for hooks and other agents; `py -m simplex_cli` (via `__main__.py`) works as an uninstalled fallback |
| Push Guard | `push_guard.py` | PreToolUse hook on Bash/PowerShell (SIMP-D2-053) — the family's FIRST DENYING hook: denies agent-driven `git push` of any simplex_mind branch outside {master, develop}, plus `--delete` of protected branches, `--all`/`--mirror`, force-to-protected, non-`origin` remotes, and every post-establishment ambiguity (zero ask rows; deny message names the hand-run remediation). Markers: `[push-guard: denied '<ref>' — …]`, `[push-guard: allowed delete of '<ref>' — remediation path]`, `[push-guard degraded: … — run doctor.py]`; outcomes logged to hooks.db |
| Shared Helpers | `_common.py` | Single source for repo paths (REPO_ROOT/DATABASE_DIR/MEMORY_DIR), row_to_dict, ticket priority ordering, standard CLI epilogue (cli_finish), optional dotenv loading |
| Project Resolver | `project_resolver.py` | Shared utility for resolving project config from projects.yaml; routes ticket operations to per-project databases |

---

## memory/ — Persistent Memory Tools

| Tool | File | Description |
|------|------|-------------|
| Memory DB | `memory/memory_db.py` | SQLite CRUD for persistent memory entries (types: fact, preference, event, insight, task, relationship, decision) |
| Memory Reader | `memory/memory_read.py` | Load MEMORY.md + systems.md + daily logs at session start |
| Memory Writer | `memory/memory_write.py` | Append to daily logs and SQLite; supports `--ticket` cross-reference; auto-appends a `project:<name>` tag to DB rows when a project is active (the tag protocol_gate's cadence check queries) |
| Memory Sync | `memory/memory_sync.py` | Update the marker-delimited AUTO-SYNC block in MEMORY.md from memory.db; all hand-curated content outside the block is preserved verbatim |
| Session Digest | `memory/session_digest.py` | Focused session-start context: open tickets, decisions, systems, git log (< 200 lines); broken subsystems render as `UNAVAILABLE — <reason>` (never a false `Open: 0`); prints `CONFIG LOST` / `ONBOARDING INCOMPLETE` self-heal lines via doctor's `classify_onboarding()`; AWAITING YOUR CONFIRMATION section lists tickets parked at `pending_user_verification` (SIMP-D2-063); open count is the uncapped total (SIMP-D2-058) and Recent Decisions shows the 5 newest at up to 800 chars (SIMP-D2-071) |
| Embedding Gen | `memory/embed_memory.py` | Vector embeddings for semantic search (optional OpenAI) |
| Semantic Search | `memory/semantic_search.py` | Cosine similarity search over embeddings |
| Hybrid Search | `memory/hybrid_search.py` | Combined BM25 + vector search |
| Post-Run Writer | `memory/memory_post_run.py` | Reads metrics JSON after each run; writes insight entry, upserts model-performance fact, creates anomaly tickets |
| Protocol Gate | `memory/protocol_gate.py` | UserPromptSubmit hook: deterministic protocol enforcement — nags when 5+ tickets resolved since last memory write (scoped per project via `project:<name>` tags, global fallback until the first tagged write), re-surfaces pending autotune candidates mid-session, detects auto-memory-instead-of-memory.db substitution, demands that diagnosis reframes of user-reported bugs be surfaced before implementation (fourth check, `split_from` proxy — SIMP-D2-063); read-only, throttled, always fail-open; prints a visible `[protocol-gate: …]` marker when it fires and a once-per-session `[protocol-gate degraded: …]` marker when a check errors |
| Memory Recall | `memory/memory_recall.py` | UserPromptSubmit hook (SIMP-D2-072): the read half of memory.db made automatic — BM25 (hybrid_search's scorer, stopwords dropped, absolute floor of ≥ 2 shared content tokens and ≥ 25% prompt coverage before an entry scores at all — SIMP-D2-077) + stored-embedding cosine of each prompt against active-project + global entries with importance ≥ 6; injects ≤ 2 entries (≤ 1,500 chars each) once per session each with a `[memory-recall: #id]` marker; prompt embedding skipped when keywords already select strongly; bumps `last_accessed`/`access_count` + `memory_access_log` (the only memory.db write); hooks.db events; fail-open with a once-per-session `[memory-recall degraded: …]` marker |
| Hook State Store | `memory/hook_state.py` | Shared library for the hook layer (SIMP-D2-038): durable per-session state + append-only `hook_events` observability log in `database/hooks.db` (WAL, 90-day retention, every call fail-open); replaced the leaked temp-dir JSON state files |

---

## tickets/ — Ticket Tracking Tools

| Tool | File | Description |
|------|------|-------------|
| Ticket DB | `tickets/ticket_db.py` | SQLite CRUD core for per-project ticket tracking; prefix resolved from projects.yaml via project_resolver; supports `--target` routing; schema v2 (SIMP-D2-063: `origin`, `split_from`, `pending_user_verification` status; rebuild migration is one atomic transaction with a row-presence assertion — SIMP-D2-070) and the closure guard inside `update_ticket()`: `done`/`wont_fix` on user-reported (or NULL-origin) bugs is denied without `user_confirmed`, outcomes logged to hooks.db event `closure_guard` |
| Ticket Create | `tickets/ticket_create.py` | CLI: create a ticket (type, title, project, priority, description, --target; `--origin` required for bugs, `--split-from <parent-id>` records split lineage); prints a WARN listing near-duplicate titles (`ticket_db.find_similar_tickets`, difflib/Jaccard ≥ 0.6, any status) before creating — advisory, never blocks (SIMP-D2-071) |
| Ticket Update | `tickets/ticket_update.py` | CLI: update status (incl. `pending_user_verification`), priority, notes, title, description; `--user-confirmed "<verbatim user words>"` unlocks a guarded closure and is stored on the ticket as an audit line; field updates run before `--note` so a closure-guard denial leaves the ticket untouched (--target or auto-infer from ID prefix) |
| Ticket List | `tickets/ticket_list.py` | CLI: list/filter tickets by status, type, project, priority (--target, --all-projects); table-only by default with `--json` for the machine block, `--limit 0` = unlimited, truncation banner as first line when rows are cut (SIMP-D2-054); `--query` = case-insensitive LIKE search over title+description, all statuses + unlimited by default, unclipped titles + description-match context lines (SIMP-D2-055; notes column deliberately not searched — append-only logs are not ticket identity) |
| Ticket Read | `tickets/ticket_read.py` | CLI: get full detail for a single ticket by ID (--target or auto-infer from ID prefix) |
| Ticket Migrate | `tickets/ticket_migrate.py` | One-time migration from shared tickets.db to per-project databases (historical; keep for reference) |
| Ticket Renumber | `tickets/ticket_renumber.py` | One-time migration of legacy PREFIX-NNN ids to machine-scoped PREFIX-<MACHINE>-NNN across ticket DBs, memory.db, and daily logs (`--dry-run` to preview; run once per machine) |
| Ticket Gate | `tickets/pretooluse_gate.py` | PreToolUse hook (SIMP-D2-039): warn-once demand when a file-editing tool call starts with no open/in_progress ticket in the routed DB that was created or touched (updated_at) since the session started — session_start taken from protocol_gate's stamp, else stamped on first call minus a 120 s grace (SIMP-D2-071: the any-open-ticket check never fired in 2,177 invocations); skips paths outside the brain/project trees; never denies, never touches permissionDecision; logs every decision to hooks.db (the warn→deny evidence base); visible `[ticket-gate: …]` / `[ticket-gate degraded: …]` markers |

---

## subconscious/ — Context-Triggered Reasoning Philosophy

| Tool | File | Description |
|------|------|-------------|
| Subconscious Indexer | `subconscious/subconscious_index.py` | Embeds philosophy pieces from the repo's `subconscious/` directory (frontmatter = generic default keywords), merged with the local personal keyword overlay (`database/memory/subconscious_keywords.json`, gitignored), into `database/memory/subconscious_index.json`; re-run after editing pieces or keywords (`--list` to inspect) |
| Subconscious Recall | `subconscious/subconscious_recall.py` | UserPromptSubmit hook: matches each prompt against the index (keywords primary, cosine ≥0.70 rescue), injects ≤2 matching pieces as context, each re-armed 30 eligible prompts after it last fired (SIMP-D2-074 — once-per-session left a 10-piece library silent after ~5 prompts); the prompt embedding is skipped when keyword hits already fill the slots; always fail-open; prints a visible `[subconscious: …]` marker line when pieces fire |
| Subconscious Miner | `subconscious/subconscious_mine.py` | Mines conversation_history.db user prompts against the index: coverage, keyword gaps, new-group candidate clusters, uncovered n-grams; markdown report for curation (`--db`, `--since`, `--out`) |
| Subconscious Autotune | `subconscious/subconscious_autotune.py` | Weekly cron: mines gated keyword candidates (support/precision/fire-rate admission gates) into a pending queue for in-session review — nothing applied without approval (`--review`, `--approve`, `--reject`, `--dry-run`); state + journal machine-local |

---

## conversation/ — Conversation History Tools

| Tool | File | Description |
|------|------|-------------|
| Conversation DB | `conversation/conversation_db.py` | SQLite CRUD + FTS5 for verbatim conversation transcripts |
| Conversation Ingester | `conversation/conversation_ingest.py` | Parse Claude Code JSONL files into conversation_history.db; multi-source directory support; captures per-response token usage; since SIMP-D2-073 also stores compact `tool_use` (tool name + key inputs, ≤ 1,000 chars) and `tool_result` (≤ 500 chars, ERROR-flagged) rows under `messages.kind`, so history search finds commands, paths and outputs; cron-friendly |
| Conversation Reader | `conversation/conversation_read.py` | CLI: list sessions, get transcript (tool rows labelled TOOL_USE / TOOL_RESULT), full-text search with `--kind text\|tool_use\|tool_result`, recent messages, stats incl. per-kind counts, token totals + per-month breakdown |
| Conversation Purge | `conversation/conversation_purge.py` | Delete stored transcripts by project/age/session (`simplex history purge`); preserves token usage by default, requires --yes, see PRIVACY.md |
