# PRIVACY.md — What simplex_mind Stores, Where, and How to Remove It

simplex_mind is a local-first system: everything it collects lives in SQLite files under
`database/` in this repo, which is gitignored runtime state — **nothing is committed, synced,
or sent anywhere by default**. This file is the honest inventory.

## What is collected

| Data | Where | How |
|------|-------|-----|
| **Verbatim conversation transcripts** (your prompts + assistant responses, plus compact tool rows: tool name and key inputs such as the shell command or file path, capped at 1,000 chars, and the first 500 chars of each tool result — SIMP-D2-073) | `database/conversation_history.db` (`sessions`, `messages` + full-text index) | Ingested from Claude Code's own JSONL transcripts under `~/.claude/projects/` — by a Stop hook after every response and a 5-minute cron/Task Scheduler job |
| **Per-response token usage** (input/output/cache counts, model, timestamps) | `database/conversation_history.db` (`message_usage`) | Same ingestion; kept deliberately long-term so cost accounting survives Claude Code's ~30-day transcript cleanup |
| **Memories** (facts, decisions, preferences you or the agent record) | `database/memory/memory.db`, `database/memory/MEMORY.md`, daily logs | Written explicitly via `memory_write.py` / `simplex memory write`. The memory-recall hook records which entries it injected (`last_accessed`, `access_count`, `memory_access_log`) — local access bookkeeping, nothing leaves the machine |
| **Memory embeddings** (vector representations of memory content) | `database/memory/memory.db` | Computed **locally** via fastembed by default. If an OpenAI API key is configured, `embed_memory.py` falls back to OpenAI — memory content is then sent to OpenAI. No key, no egress. |
| **Tickets** (work items, notes — on user-reported bugs this includes the verbatim user confirmation passed via `--user-confirmed`, kept as a closure audit line) | `database/tickets.db` per project | Written via ticket tools |
| **Project metadata** (name, description, tech stack, ticket prefix, onboarding state) | `database/config.json` (local, never committed) | Written during onboarding via `init.py` flags |
| **Subconscious keyword mining** | `database/memory/subconscious_*.json` | Reads your local transcripts to propose trigger keywords; runs locally |
| **Hook activity log** (per-prompt hook check outcomes: hook name, outcome, short reason, duration; per-session hook state incl. the session-start timestamp) | `database/hooks.db` (`hook_events`, `hook_session_state`) | Written by the registered hooks (session digest, protocol gate, subconscious recall, memory recall, ticket-gate, push guard, evidence capture, verify-gate), by the ticket closure guard and by the memory-write duplicate guard (verdict only, never the content); auto-pruned after 90 days; not included in `simplex backup`; delete the file to remove it |
| **Verification evidence** (which files you or the agent edited — suffix only — and which test/lint/build commands ran, with pass/fail; the first 120 chars of the command) | `database/hooks.db` (`evidence`) | Written by the PostToolUse `evidence_capture.py` hook (SIMP-D2-042); same 90-day pruning; delete the file to remove it |
| **Session headers, keywords and summaries** (first prompt, ticket ids, edited file names, a keyword list per session; a prose summary when you run the distiller) | `database/conversation_history.db` (`sessions.header/keywords/summary`) | Header + keywords are derived locally at ingest; the summary comes from a headless model call you start yourself (`simplex distill`) — the transcript is sent to the model provider for that call, never automatically |
| **Memory candidates** (facts proposed by the distiller, awaiting your approve/reject) | `database/memory/distiller_state.json` (local, gitignored) | Written by `simplex distill`; approved entries move into memory.db with `provenance=distiller`; delete the file to discard the queue |
| **Retire proposals** (memory.db entry ids + a reason per rule, awaiting your approve/reject; the rejected history) | `database/memory/memory_sweep_state.json` (local, gitignored); journal in `logs/memory_sweep.log` | Written by the weekly `memory_sweep.py` job from deterministic rules, locally; approving retires the entry softly (`is_active = 0`, row kept); delete the file to discard the queue |
| **Manual-test checklists** (steps, your `[x]` marks and pasted terminal output; screenshots you add) | `testing/<date>/` in the repo (committed on develop only, never on master); `testing/**/evidence/` is gitignored | Written by `simplex checklist new` and by you; `simplex checklist complete` moves finished rounds into `completed/`. Remember that pasted output is committed on develop — keep secrets out of it |

## Where it does NOT go

- Not into git: `database/*` is gitignored (only `ARCHITECTURE.md`, `MEMORY.md`, `systems.md` are tracked). The exception is `testing/` (checklists with your pasted evidence), which is committed on develop and stripped from every master merge.
- Not to any server: there is no telemetry, no sync, no remote storage in this system.
- The only automatic potential egress is the **optional** OpenAI embedding fallback above, and it is off
  unless you configure a key. `simplex distill` sends one session transcript to the model provider per
  run, and only when you run it.

## How to remove data

- **Transcripts:** `simplex history purge --older-than 90 --dry-run` to preview, then re-run
  with `--yes`. Selectors: `--project`, `--older-than <days>`, `--session <id>`, `--all`.
  Token-usage rows are preserved by default (cost accounting); add `--with-usage` to remove
  them too, and `--vacuum` to reclaim disk space.
- **Upstream copies:** Claude Code's own transcripts under `~/.claude/projects/` are the
  source the ingester reads. Purging the database does not touch them — delete those JSONL
  files separately if you want the content gone everywhere. (Claude Code also cleans them up
  itself after ~30 days.)
- **Memories:** find the entry with `simplex memory search --query "..."`, then retire it with
  `simplex memory retire <ID> --reason "..."` (soft: the row stays with `is_active = 0` and is
  hidden from every read path; `simplex memory restore <ID>` reverses it), or delete
  `database/memory/memory.db` and the markdown logs outright for hard removal.
- **Backups:** `simplex backup` writes copies under `database/backups/` — delete old backup
  directories along with anything you purge.
- **Everything:** deleting the `database/` directory removes all collected data on this
  machine; `init.py` recreates empty scaffolding.

## Multi-machine note

Each machine keeps its own `database/` — there is no cross-machine sync, so removal is
per-machine (this is also why `config.json` is local: see SETUP.md's fresh-clone vs
lost-config detection). If you gave someone a clone of this repo, they received **no
data**: a fresh clone contains empty scaffolding only.
