# PRIVACY.md — What simplex_mind Stores, Where, and How to Remove It

simplex_mind is a local-first system: almost everything it collects lives under
`database/` in this repo (SQLite files and a few JSON queues), which is gitignored runtime state; the table names the exceptions (`logs/`, `testing/`, the bench folder, the scratch folders `<repo>/.work/`, the statusline's files if you install it) — **nothing is synced, and of what it collects only the `testing/` checklists (on develop) and
`database/memory/MEMORY.md`, which `memory_sync.py` keeps in step with memory.db, are committed**. One scheduled job sends data out: the weekly subconscious miss audit sends your
recent prompts to the model provider to label them. A new install sets it up only if you opt in, on every OS
(`bootstrap.sh --with-audit`, or `setup_cron.sh --with-audit` / `setup_windows_tasks.ps1 -WithAudit`). On a
Windows machine set up before 2026-10-21 the task was registered by default, and re-running the setup without
`-WithAudit` leaves it in place: check with `Get-ScheduledTask SimplexMind-SubconsciousAudit` in PowerShell.
See "Where it does NOT go" for the limits and how to stop it. This file is the honest inventory.

## What is collected

| Data | Where | How |
|------|-------|-----|
| **Verbatim conversation transcripts** (your prompts + assistant responses, plus compact tool rows: tool name and key inputs such as the shell command, the file path, the prompt given to a subagent or the text of a plan, capped at 1,000 chars, and the first 500 chars of each tool result — SIMP-D2-073) | `database/conversation_history.db` (`sessions`, `messages` + full-text index) | Ingested from Claude Code's own JSONL transcripts under `~/.claude/projects/` — by a Stop hook after every response and a 5-minute cron (`scripts/setup_cron.sh`) / Task Scheduler job |
| **Token usage** (per transcript record: input/output/cache counts, model, timestamps, the API response id, and whether the row is the one counted for its response; for a subagent's rows also the agent id, the agent type and the first ticket id its brief names) | `database/conversation_history.db` (`message_usage`) | Same ingestion; kept deliberately long-term so cost accounting survives Claude Code's ~30-day transcript cleanup. Subagent transcripts (`<session>/subagents/agent-<id>.jsonl`) are read for these rows only: their messages are not stored |
| **Memories** (facts, decisions, preferences you or the agent record) | `database/memory/memory.db`, `database/memory/MEMORY.md`, daily logs | Written explicitly via `memory_write.py` / `simplex memory write`. The memory-recall hook records which entries it injected (`last_accessed`, `access_count`, `memory_access_log`) — local access bookkeeping, nothing leaves the machine |
| **Memory embeddings** (vector representations of memory content) | `database/memory/memory.db` | Computed **locally** via fastembed (required dependency). Only if fastembed is missing **and** `openai` is installed **and** `OPENAI_API_KEY` is set does `embed_memory.py` use OpenAI, and memory content then goes to OpenAI. If `HELICONE_API_KEY` is also set, those calls go through Helicone (oai.helicone.ai). The first fastembed use downloads the model once. |
| **Tickets** (work items, notes — on user-reported bugs this includes the verbatim user confirmation passed via `--user-confirmed`, kept as a closure audit line) | `database/tickets.db` per project | Written via ticket tools |
| **Project metadata** (name, description, tech stack, ticket prefix, onboarding state) | `database/config.json` (local, never committed) | Written during onboarding via `init.py` flags |
| **Subconscious audit labels and trigger overlay** (per prompt: message id, session id, timestamp, a moment label, and the short phrase from your prompt that signalled it; your approved trigger phrases) | `database/memory/subconscious_audit_state.json`, `database/memory/subconscious_keywords.json`, `subconscious_index.json` (derived); journal in `logs/subconscious_audit.log` | Labels come from the weekly audit's model call (see "Where it does NOT go"). The overlay is written only when you approve a proposal. Delete the state file to discard labels; the next run pays to label them again. |
| **Hook activity log** (per-prompt hook check outcomes: hook name, outcome, short reason (for the preference detector and subconscious recall, the matched phrase from your prompt; for the agent guard, the agent type, and the name of every Skill call, plugin skills included), duration; per-session hook state incl. the session-start timestamp) | `database/hooks.db` (`hook_events`, `hook_session_state`) | Written by the registered hooks (session digest, protocol gate, subconscious recall, memory recall, ticket-gate, push guard, pip guard, evidence capture, verify-gate, agent guard), by the ticket closure guard and by the memory-write duplicate guard (verdict only, never the content); auto-pruned after 90 days; not included in `simplex backup`; delete the file to remove it |
| **Verification evidence** (which files you or the agent edited — suffix only — and which test/lint/build commands and git commits ran, with pass/fail; the first 120 chars of the command) | `database/hooks.db` (`evidence`) | Written by the PostToolUse `evidence_capture.py` hook (SIMP-D2-042); same 90-day pruning; delete the file to remove it |
| **Agent launch log** (per subagent launch: time, session id, tool-call id, agent type, up to 8 ticket ids named in the launch, the model and effort its definition file sets, launched or refused with the reason, and the first 200 chars of the launch description) | `database/hooks.db` (`agent_launches`) | Written by the PreToolUse `agent_guard.py` hook (SIMP-D1-079); read by `simplex agents` and the protocol gate; rows older than 90 days are removed the next time a launch is logged; not included in `simplex backup`; delete the file to remove it |
| **Session headers, keywords and summaries** (first prompt, ticket ids, edited file names, a keyword list per session; a prose summary when you run the distiller) | `database/conversation_history.db` (`sessions.header/keywords/summary`) | Header + keywords are derived locally at ingest; the summary comes from a headless model call you start yourself (`simplex distill`) — the transcript is sent to the model provider for that call, never automatically |
| **Memory candidates** (facts proposed by the distiller, awaiting your approve/reject) | `database/memory/distiller_state.json` (local, gitignored) | Written by `simplex distill`; approved entries move into memory.db with `provenance=distiller`; delete the file to discard the queue |
| **Retire proposals** (memory.db entry ids + a reason per rule, awaiting your approve/reject; the rejected history) | `database/memory/memory_sweep_state.json` (local, gitignored); journal in `logs/memory_sweep.log` | Written by the weekly `memory_sweep.py` job from deterministic rules, locally; approving retires the entry softly (`is_active = 0`, row kept); delete the file to discard the queue |
| **Manual-test checklists** (steps, your `[x]` marks and pasted terminal output; screenshots you add) | `testing/<date>/` in the repo (committed on develop only, never on master); `testing/**/evidence/` is gitignored | Written by `simplex checklist new` and by you; `simplex checklist complete` moves finished rounds into `completed/`. Remember that pasted output is committed on develop — keep secrets out of it. `simplex checklist complete` replaces your username, hostname, shell prompts and home paths with `<user>`/`<host>` before the files move (`--no-scrub` skips this) |
| `logs/*.log` (gitignored) | one-line job journals (ingest, distiller, subconscious audit, memory sweep); `subconscious_audit.log` quotes proposed trigger phrases from your prompts | delete freely. |
| **Agent office** (only while you run `simplex office up`) | In memory only; `database/office_state.json` (port, process id, a random instance id) and `logs/office.log` (start/stop and one line per agent event: event type and agent id; rotated to `office.log.1` past 1 MB), both local and gitignored | Reads the per-agent files Claude Code writes under `~/.claude/projects/` and shows, on a page served to this computer only (127.0.0.1): each running subagent's type, the first 80 characters of its task description, and per tool call the tool name, a file's base name, the first 60 characters of a shell command, the first 30 of a search pattern, a fetched URL's host name or a skill's name. A command or pattern is cut, not cleaned: whatever its first characters hold (a folder name, a token typed on the command line) is shown on the page. No prompt text, no results, no thinking and no final answers are read out. Nothing is sent anywhere and the page loads nothing from the internet. `simplex office down` stops it and the roster is gone. |
| **Agent bench runs** (sandbox copies of the brain's code and instruction files, fixture data only, each run's stream-json transcript, `report.md`) | `%TEMP%\simplex-bench\<UTC>\` on Windows, `$TMPDIR/simplex-bench/…` on macOS (a `/var/folders/…` path), `/tmp/simplex-bench/…` on Linux, or `--out` | Written only by `simplex bench`. Each run sends the fixture task and the copied instruction files to the model provider and spends money; `--dry-run`, `--self-test` and `--list-tasks` make no calls. Never cleaned automatically, so delete the folder when done. |
| **Delegated-work papers** (briefs, agent reports, and review packages: the commit list, the files changed and the full diff with ten lines of context, including the content of new files that are not gitignored) | `<repo>/.work/<TICKET-ID>/` in the repository the ticket belongs to, ignored by git there (`"work_dir"` in `database/config.json` moves every folder under one root) | Written by `simplex review-package` and by the agents. Stays on this machine. Never cleaned automatically, not touched by `simplex history purge`, not in `simplex backup`: delete a ticket's folder when its work is done |
| **Recall battery snapshots and cases** (full copies of memory.db, the memory tree drafts made for them, and battery files holding your past messages with the conversation turns before them) | `database/memory/battery/` and `database/memory/recall_battery_*.yaml` (local, gitignored) | Written by `simplex memory battery snapshot`, `simplex memory tree draft --db`, `simplex memory tree apply --db` (one more full copy beside the snapshot, `.pre-apply-<UTC>.db`) and by the agent drafting the cases (SIMP-D1-098). Stays on this machine. A snapshot is a copy at one moment: a memory retired or deleted later is still in it. Never cleaned automatically, not touched by `simplex history purge`, not in `simplex backup`: delete the folder and the files when the comparison is done |
| **Recall eval samples, pools, judge runs and reports** (copies of your real messages with the conversation turns before them, the memories each recall system showed for them, the judge's ratings, `recall-eval.md` and the page `recall-comparison.html`, which loads nothing from the network) | `database/memory/eval/` (local, gitignored) | Written by `simplex memory eval sample`, `pool`, `judge` and `report` (SIMP-D1-155) only when you run them. Stays on this machine except what `judge` sends (see below). Never cleaned automatically, not touched by `simplex history purge`, not in `simplex backup`: delete the folder when the comparison is done |
| **Statusline state** (only if you install `scripts/statusline.sh`: the status JSON Claude Code passes to it, overwritten on each refresh; a 60-second cache of your usage figures; a 30-second cache of ticket counts; when Claude Code's status JSON gives no elapsed time, one start-time file per session, named with the session id) | `/tmp/claude_session_state.json` and `~/.cache/claude-statusline/` on Linux/macOS, `%LOCALAPPDATA%\Temp` on Windows | Written by the statusline on each refresh. To show the usage bars it reads your Claude Code OAuth token (`~/.claude/.credentials.json`, or the Keychain on macOS) and sends it to `https://api.anthropic.com/api/oauth/usage`; the token is not stored. Delete the files freely; remove the `statusLine` entry from `~/.claude/settings.json` to stop it |

## Where it does NOT go

- Not into git: `database/*` is gitignored (only `ARCHITECTURE.md`, `MEMORY.md`, `systems.md` are tracked). The exception is `testing/` (checklists with your pasted evidence), which is committed on develop and stripped from every master merge.
- Not to any storage server: there is no telemetry, no sync, and no remote copy of your databases.
  The only outbound traffic is the model-provider calls below. The optional statusline, if you install it, also asks api.anthropic.com for your usage figures (see its row above).
- Two paths send data automatically. (1) The **weekly subconscious miss audit** (Sunday 04:00;
  cron only if installed with `--with-audit`; Windows task `SimplexMind-SubconsciousAudit`, registered
  with `-WithAudit`, or by default on a machine set up before 2026-10-21, and never removed by a re-run)
  sends your not-yet-labelled prompts to the model provider through headless `claude -p`: at
  most 5 calls of 40 prompts per run, and long prompts are clipped to their first 600 and last
  200 characters. To stop it on macOS/Linux, re-run
  `scripts/setup_cron.sh` without `--with-audit` (the managed block is rewritten without the
  audit line) or `scripts/setup_cron.sh --remove` to drop all simplex_mind cron jobs; on
  Windows run `Unregister-ScheduledTask -TaskName SimplexMind-SubconsciousAudit -Confirm:$false`
  in PowerShell.
  (2) The **optional** OpenAI embedding fallback above, which stays off unless you configure it.
  `simplex distill`, `simplex bench` and `simplex memory eval judge` send data only when you run
  them; the eval judge sends each sampled message, its last turns (a turn over 1,400 characters
  cut to its head and tail) and the text of the memories pooled for it, under labels with no
  memory id, through headless `claude -p`.

## How to remove data

- **Transcripts:** `simplex history purge --older-than 90 --dry-run` to preview, then re-run
  with `--yes`. Selectors: `--project`, `--older-than <days>`, `--session <id>`, `--all`.
  Token-usage rows are preserved by default (cost accounting); add `--with-usage` to remove
  them too, and `--vacuum` to reclaim disk space. The preserved rows keep the agent type and ticket id of subagent usage; `--with-usage` removes a session's subagent rows with it. The purge does not touch `database/hooks.db` (the agent launch log) or the `.work/` folders.
- **Upstream copies:** Claude Code's own transcripts under `~/.claude/projects/` are the
  source the ingester reads. Purging the database does not touch them — delete those JSONL
  files separately if you want the content gone everywhere. (Claude Code also cleans them up
  itself after ~30 days.) A forced re-ingest (`simplex history ingest --force`, asked for once after updating from before 2026-10-13) reads those files again from the start, so a purged session whose JSONL file still exists comes back: delete the files first.
- **Memories:** find the entry with `simplex memory search --query "..."`, then retire it with
  `simplex memory retire <ID> --reason "..."` (soft: the row stays with `is_active = 0` and is
  hidden from every read path; `simplex memory restore <ID> --reason "..."` reverses it), or delete
  `database/memory/memory.db` and the markdown logs outright for hard removal.
- **Backups:** `simplex backup` writes copies under `database/backups/` — delete old backup
  directories along with anything you purge.
- **Old autotune leftovers:** Machines that ran the pre-SIMP-D2-130 autotune may still hold
  `database/memory/subconscious_autotune_state.json` and `logs/subconscious_autotune.log`;
  nothing reads them any more, so delete them.
- **Everything:** deleting the `database/` directory removes the databases and queues on this machine; `init.py` recreates empty scaffolding. `logs/`, `testing/`, the scratch folders `.work/`, any bench folder and the statusline's files are separate: see their rows above.

## Multi-machine note

Each machine keeps its own `database/` — there is no cross-machine sync, so removal is
per-machine (this is also why `config.json` is local: see SETUP.md's fresh-clone vs
lost-config detection). If you gave someone a clone of this repo, they received **no
data**: a fresh clone contains empty scaffolding only.
