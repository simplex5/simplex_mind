# simplex_mind

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)

The **brain repo** — a project-agnostic AI agent toolkit that provides persistent memory, ticket tracking, conversation history, structured git commits, and a response summary protocol. It sits alongside your project repos as a sibling, not inside them.

> **New here?** [HUMAN_INSTRUCTIONS.md](HUMAN_INSTRUCTIONS.md) is the step-by-step quick start — clone, initialize, add a project, and how to verify it worked.

> **On native Windows?** See [SETUP-WINDOWS.md](SETUP-WINDOWS.md) — install its prerequisites, then run the same `scripts/bootstrap.sh` in Git Bash; it registers Task Scheduler tasks (`scripts/setup_windows_tasks.ps1`) instead of cron jobs.

> **What does it store about me?** [PRIVACY.md](PRIVACY.md) — the honest inventory: transcripts, token usage, memories; all stored on this machine, and how to remove any of it.

## Why does an AI need a brain? (the five-year-old version)

Imagine a really smart helper who comes to your house every day. They can build anything you
ask. But every morning they wake up and forget **everything** — your name, what you built
yesterday, the rules you told them, even the thing that was broken when they left.

So every day you start over. You explain the whole project again. You tell them the same rules
again. They fix the same thing twice, or break the thing they fixed yesterday, because they
don't remember it was ever broken.

simplex_mind is the helper's backpack. It stays at your house, and the helper puts it on every
morning before saying hello. Inside are:

- **A notebook of things you decided** — "we use the blue paint", "never touch the roof" — so
  they don't ask again, and don't do the thing you said not to do. (memory)
- **A to-do list with checkboxes** — every broken thing and every wish gets a numbered card,
  and a card is only crossed off when you say it's really fixed. (tickets)
- **A diary of every conversation** — so "remember what we talked about last Tuesday?" has an
  answer instead of a blank stare. (conversation history)
- **A list of house rules the helper can't skip** — like "always write a card before you touch
  anything" and "never push that branch online". The backpack checks them, not the helper's
  mood. (hooks and gates)

That's the whole idea: the AI is the helper, simplex_mind is the backpack, and the backpack is
the part that remembers. You keep the backpack; you can swap helpers (Claude Code, Codex,
Cursor …) and the next one puts on the same backpack.

## Architecture

```
~/projects/
├── simplex_mind/              ← brain repo (your AI agent launches here)
│   ├── CLAUDE.md              ← instructions for Claude Code
│   ├── AGENTS.md              ← instructions for Codex / Cursor / Windsurf
│   ├── PRIVACY.md             ← what is stored, where, how to remove it
│   ├── projects.yaml          ← maps project names → paths
│   ├── office/                ← agent office page: source, images, committed bundle (simplex office up)
│   ├── testing/               ← manual-test checklists by day (develop only — never on master)
│   ├── .github/workflows/     ← CI (pytest + ruff on ubuntu/macos/windows, bootstrap job with the readiness check)
│   ├── .claude/agents/        ← subagent definitions (implementer-s/-m/-l for the brain's own code and project-implementer-s/-m/-l for any project's code, one per ticket size; code-reviewer-m/-l; rechecker for fix rounds; verifier for checking work and checklist passes; researcher; scribe; a project's own agents, such as the Unity project's, are generated from its manifest as `<project>--<name>`, with -s/-m/-l variants when its role declares sizes); the only place a model or an effort is set; simplex bench has a suite for scribe
│   ├── .claude/skills/        ← the delegated-work procedure and its three brief templates (loaded when used)
│   ├── scripts/               ← bootstrap.sh, setup_cron.sh, setup_windows_tasks.ps1, statusline.sh (reference copy of the Claude Code statusline; install: cp to ~/.claude/statusline.sh)
│   ├── logs/                  ← job journals (ingest, sweep, distiller; gitignored)
│   ├── database/              ← all persistent data
│   │   ├── memory/            ← memory.db, MEMORY.md, systems.md, logs/,
│   │   │                            distiller_state.json, memory_sweep_state.json (queues, gitignored)
│   │   ├── config.json        ← local onboarding/config state (never committed)
│   │   ├── tickets.db         ← simplex_mind's own (fallback) ticket DB
│   │   ├── conversation_history.db  ← conversation transcripts + token usage
│   │   ├── hooks.db           ← hook session state, event log, verification evidence, agent launch log (runtime, gitignored)
│   │   ├── file_keep.json     ← the file sweep's folder rules and keep entries (committed)
│   │   ├── file_sweep_state.json ← the file sweep's queue and this machine's keeps (gitignored)
│   │   ├── backups/           ← `simplex backup` snapshots (gitignored)
│   │   └── ARCHITECTURE.md
│   ├── src/utils/agent_skills/ ← the tools (script paths, always work)
│   └── src/simplex_cli/       ← installable `simplex` CLI (pip install -e .)
│
├── simplex_archive/           ← files the file sweep moved out of the brain (a plain folder: never a repo, never uploaded)
│
├── my-project/               ← project workspace (branches freely)
│   ├── CLAUDE.md.ref          ← project-specific instructions
│   ├── database/tickets.db    ← this project's tickets (each project has its own)
│   ├── src/                   ← project code
│   └── ...
│
└── (future projects)/
```

**Key insight:** Your agent's operational state (instructions, memory, tickets, conversation history) lives in simplex_mind and is stable. Project code lives in its own repo and branches freely. Switching branches in a project repo never affects the agent's brain.

## Compatible AI Tools

| Tool | Instruction file |
|------|-----------------|
| Claude Code | `CLAUDE.md` |
| OpenAI Codex, Cursor, Windsurf, GitHub Copilot Workspace | `AGENTS.md` |

## What's included

- **Memory system** — SQLite-backed with daily logs, MEMORY.md sync, systems inventory, session digest, and local semantic search (fastembed)
- **Memory hygiene** — entries are superseded (`memory write --supersedes <ID>`) or retired (`simplex memory retire`) rather than deleted, and `simplex memory restore` reverses either; a near-duplicate guard refuses a write that an existing entry already covers and names the exits; `authored_at` dates a fact by when it was decided; a weekly sweep (`simplex memory sweep`) proposes retirements from deterministic rules into a queue that only the user approves (SIMP-D2-093/094/102)
- **Memory tree and recall measurement**: memories hang under context nodes (`simplex memory tree`), each write is filed under the best node automatically and a weekly upkeep grows new nodes; automatic recall walks the tree with the prompt's words (live setting V6, SIMP-D1-173). `simplex memory battery` replays labelled cases and `simplex memory eval` compares recall systems on your real messages with a blind model judge and a local report page, both on copies of memory.db (`memory eval judge` spends money, capped by `--budget-usd`; SIMP-D1-098, SIMP-D1-155)
- **File sweep** — `simplex files scan` answers "is this file used?" by following hooks, commands, scripts, imports and doc links from the roots; the weekly job queues the unused ones, the session proposes them to you as a table, and a file you let go is moved to `simplex_archive` beside the checkout (hash-checked, listed in its INDEX.md), never deleted. Keep entries with a reason and a review date live in `database/file_keep.json`; `git_commit.py commit` refuses a new file nothing uses, and `simplex ci` fails on a tracked file neither used nor kept
- **Ticket tracker** — JIRA-like issue tracking (configurable PREFIX-<MACHINE>-NNN IDs) with CLI tools; per-project databases routed via `projects.yaml`; a closure guard keeps user-reported bugs from closing without the user's verbatim confirmation; what is found while working a ticket is recorded on it as a finding and holds it open until resolved, `simplex ticket merge <CHILD> --into <PARENT>` folds a ticket into the one it belongs to (`--undo` reverses), `--subject` and `--epic` group related tickets, `simplex ticket list --next 10` lists the open bugs to work next by priority, and the `consideration` type records a problem seen on placeholder content without putting it in the work queue (SIMP-D2-155/157)
- **Conversation history** — Verbatim transcript storage from AI assistant JSONL transcripts, plus compact tool-call and tool-result rows so history can answer "what command ran" (SIMP-D2-073); every session carries a stored header (first prompt, tickets touched, files edited) and keyword list, and `get-session` shows an outline, `--query` context windows or `--around` one window instead of the whole transcript (SIMP-D2-043); Stop-hook + cron ingested; FTS5 search with `--kind` filter
- **Git wrapper** — Structured git operations scoped to framework files; `merge-master` merges develop into master while stripping the develop-only `testing/` tree, and only once local CI is green on all three OSes for develop's commit (or for its newest ancestor when every later commit changes only docs/**, testing/** or top-level *.md); `commit` stages `testing/` only on develop (elsewhere it prints a Skipping line; `--paths testing/...` forces it — SIMP-D2-123)
- **Review-round workflow** — every user-facing change ships with a checkbox checklist the user runs (`simplex checklist new` scaffolds it, `simplex checklist complete` closes the round, `simplex checklist audit` reports staleness); the ticket tool refuses to close a user-facing ticket without the checklist and the user's marks (SIMP-D2-080)
- **Agent office** — `simplex office up --open` opens a local page where every running Claude Code subagent is a pixel-art character at a desk, labelled with its type and its current step, with an activity log beside the room; it leaves when the agent really finishes. One Python process on 127.0.0.1 (default port 3333) reads the per-agent files Claude Code already writes, so there is no hook and nothing to configure; `simplex office down` stops it, `simplex office status` says whether it is running. The page is a patched copy of [W17ant/Claude-Office](https://github.com/W17ant/Claude-Office) (MIT) and is committed ready-built in `office/dist`; Node is needed only to rebuild it after changing `office/src`.
- **Agent bench** — `simplex bench --config MODEL:EFFORT [--config …] [--reps N]` runs a subagent definition from `.claude/agents/` (today only `scribe`, a 5-task suite) headless in throwaway sandboxes under the temp folder, grades each run deterministically and writes `report.md`; a leak guard aborts if your real memory.db or any tickets.db changes. **It spends money** (per-run cap `--budget-usd`, default 2; matrix cap `--total-budget-usd`, default 25); `--dry-run`, `--self-test` and `--list-tasks` make no model calls (SIMP-D2-126).
- **Delegated work**: when work is handed to subagents, an agent guard hook refuses a launch that sets its own model or effort, any agent type with no definition file (`Explore`, `Plan` and `claude-code-guide` excepted), a generated `<project>--` agent or skill of a project other than the session's own (every one in a branch-mode session), and a launch whose prompt or brief file names a report file Claude Code refuses (a `.md` name starting with report, summary, findings or analysis; SIMP-D1-196), and logs every launch (`simplex agents`); `simplex review-package --ticket <ID> --base <sha>` writes the diff for a review to the ticket's scratch folder `<repo>/.work/<TICKET-ID>/` in the checkout the ticket belongs to, which git must ignore (config key `work_dir` moves every folder under one root, SIMP-D1-088), and report-only agents may write only there; `simplex cost` shows tokens per session, per agent and per ticket, counted once per API response (SIMP-D1-079)
- **Memory distiller** — `simplex distill` (manual, never unattended) summarises quiet sessions with a headless model call and queues memory *candidates* for approval; nothing reaches memory.db without `--approve` (SIMP-D2-046)
- **Session digest** — Focused context loader (< 200 lines): open tickets (with the checklist path next to anything awaiting your confirmation; a capped list ends with `…and N more — run simplex ticket list --status pending_user_verification --limit 0`, SIMP-D2-135), decisions, systems, git, pending checklists, memory candidates and pending file candidates; a `RESUME:` line with the newest `HAND-OVER:` ticket note of the last 7 days, and open considerations counted on their own line; on a project branch the project's ref file is injected verbatim under a `[ref-file: …]` marker (SIMP-D2-062); broken subsystems render as `UNAVAILABLE`, never as healthy emptiness
- **Project registry** — `projects.yaml` maps project names to paths; the agent loads the active project's ref file
- **`simplex` CLI** — one installed command fronting the daily-driver tools (`pip install -e .`): `simplex doctor`, `simplex ticket list`, `simplex ticket merge`, `simplex memory search`, `simplex memory explain "<prompt>"` (why the recall hook would or would not fire), `simplex memory retire|restore|sweep`, `simplex files scan|sweep|review|resolve|archive` (unused files and the archive), `simplex memory tree` (the memory tree's nodes), `simplex memory battery` and `simplex memory eval` (recall comparisons on memory.db copies; `memory eval judge` spends money), `simplex project use <name>`, `simplex project clean <name>|--all`, `simplex checklist new|complete|audit`, `simplex distill`, `simplex bench` (subagent model/effort benchmark: spends money per run, free with `--dry-run`/`--self-test`/`--list-tasks`), `simplex review-package`, `simplex agents`, `simplex cost`, `simplex project list`, `simplex digest`, … (the command lives in the repo venv — activate it first, see HUMAN_INSTRUCTIONS.md; output is forced to UTF-8 so piping in Git Bash is safe)
- **Doctor** — a full battery of read-only health checks with per-check remediation (`simplex doctor`, exit 1 when degraded); classifies fresh-clone vs lost-config onboarding states
- **Protocol hooks** — a SessionStart digest (with the project ref file injected), a UserPromptSubmit protocol gate (memory-cadence, pending distiller/retire/file candidates, ref-file-changed and `[branch-drift: …]` demands, a demand for dispatch notes after three agent launches with no ticket write, a demand for a hand-over note and `/clear` when a piece of work is completed in a context of 500,000 tokens or more, plus a preference/correction detector that demands the memory.db write when the user's own words carry a directive), a UserPromptSubmit memory-recall hook that injects the one or two matching memory.db entries (importance ≥ 6, each once per session; `event` entries older than 14 days, background-task notifications and harness-sent prompts are skipped — SIMP-D2-020/133) (`[memory-recall: #id topic]` marker, e.g. `[memory-recall: #530 memory tree]`), a PreToolUse ticket-gate that warns once per session (`[ticket-gate: ...]` marker) when a file edit — including a call to an MCP edit tool a generated project's manifest lists (the Unity project's while it is generated) — starts with no ticket created or touched this session, a PreToolUse push guard that denies agent-driven pushes of any brain branch other than `master`/`develop` and of a master that carries `testing/`, and in a registered project repo every force-push and delete, a push to a remote other than `origin` or `--all`, and any push the ref file's `- Pushing:` line does not allow (`[push-guard: ...]` marker), a PreToolUse pip guard that refuses agent-driven package installs into the brain's venv or outside any venv (`--user`, system Python) (`[pip-guard: ...]` marker), a PreToolUse and PermissionRequest rm guard that denies a delete Claude Code would stop to ask about (a wildcard or trailing slash after a variable, the working folder or above, a delete in a subshell) and, in bypass mode, any shell permission prompt, so a background agent never waits on one (`[rm-guard: ...]` marker), a PreToolUse agent guard that refuses a subagent launch that sets its own model or effort or whose agent type has no definition file, and another project's generated `<project>--` agents and skills, logs every launch, and keeps report-only agents' Write-tool calls inside a `.work/` folder (`[agent-guard: ...]` marker), a PostToolUse evidence capture that records edits, test/lint/build runs and commits, and a Stop-hook `[verify-gate: …]` nag when code was edited and no test run passed since (SIMP-D2-042)
- **Backup & retention** — `simplex backup` (consistent SQLite snapshots) and `simplex history purge` (transcript deletion by project/age; see [PRIVACY.md](PRIVACY.md))

## Installation

Full procedure and troubleshooting: [SETUP.md](SETUP.md). Native Windows: [SETUP-WINDOWS.md](SETUP-WINDOWS.md).

**macOS, Linux and Windows** (on Windows: in Git Bash, after the [SETUP-WINDOWS.md](SETUP-WINDOWS.md) prerequisites) — clone, open Claude Code in the repo, and type `initialize`:
```bash
git clone <repo-url> ~/projects/simplex_mind
cd ~/projects/simplex_mind
claude            # then type: initialize
```
The agent asks two questions (machine ID, cron jobs), runs
`scripts/bootstrap.sh`, and asks you to restart Claude Code. Without an agent, run the
installer yourself (pick one line):
```bash
scripts/bootstrap.sh --machine L1                  # cron: yes
scripts/bootstrap.sh --machine L1 --no-cron        # skip cron
```
It is idempotent (re-running repairs a half-finished setup) and does everything: switches
the fresh clone from `master` to `develop`, finds a Python ≥ 3.10, builds `venv/` with the
requirements and the `simplex` CLI, writes `projects.yaml` (`machine: L1`, no projects),
sets a repo-local git identity if none exists, creates the databases, loads the embedding model once (the first run downloads it), installs the cron jobs via `scripts/setup_cron.sh` (on Windows the Task Scheduler tasks via
`scripts/setup_windows_tasks.ps1`), marks onboarding complete and runs
`doctor.py`. Success ends with `RESULT: HEALTHY with 1 warning(s)` (2 when your Claude Code is newer than the version the brain was last checked against) and
`simplex_mind is initialized on machine L1`. A clone needs no `git_commit.py init`.

**Scheduled jobs (cron)** — `scripts/setup_cron.sh` installs one managed block in your
crontab and leaves every other line alone: conversation-history ingestion every 5 minutes and
the weekly memory retire sweep, which also runs the file sweep. Both only queue candidates for your
in-session approval. `scripts/setup_cron.sh --print` shows the block without installing it;
`scripts/setup_cron.sh --remove` removes it.

**Projects** are added afterwards, each from its own repo (no simplex_mind branch) — see
[Adding a Project](#adding-a-project).

## Adding a Project

Full agent-guided flow: [SETUP.md#add-a-project](SETUP.md#add-a-project).

1. Register it: `simplex project add <name> --path <dir> --prefix <PFX>` (`--ref-file <file>` when the ref file is not `CLAUDE.md.ref`) writes the local `projects.yaml` entry (no `branch:`) and creates the ref file, `simplex-systems.md` and the ticket database in the project's own folder when missing. It never makes a simplex_mind branch and never commits.
2. Fill in the ref file (`CLAUDE.md.ref`) with the project's facts; add a `simplex.yaml` only when the project needs its own agents, skills, hooks or MCP servers.
3. Switch it on: `simplex project use <name>`, then start a fresh `claude`; or, in an open session, `! simplex project use <name>` inside it, then `/clear` (run in another terminal, the command leaves open sessions on their project). Your agent loads the project's instructions.
4. Commit the new files in the project's own repo (`project add` prints the line). An existing project on a new machine: clone its repo and run the same `project add` with its existing prefix and its ref file's name (its files are kept).

The active project is the local `active_project` setting when one is set (`simplex project use <name>` writes it and generates the project's agents, skills and MCP servers from its manifest, beside those of projects generated before, refusing a project whose old brain branch still carries more than its systems.md section; each session uses only its own project's agents and skills, the others are listed but refused and a branch-mode session uses none; `simplex project use --clear` clears the setting only and, with `simplex project use <other>`, is all leaving a project needs; `simplex project clean <name>|--all` removes generated files, only right before a `git checkout` of a brain branch and on the user's word, and refuses while a session of that project was active in the last 24 hours unless `--user-confirmed "<the user's words>"` is passed; a tab (one running Claude Code) keeps its project across `/clear`: to switch a tab, run the command inside it (`! simplex project use <name>`, or ask the agent), then `/clear`; the same command in a separate terminal changes only what new sessions start on, and a fresh `claude` starts on the last project switched to; a resumed session keeps its project; a session with no project keeps none, whatever the setting says). With no setting it is derived from the current simplex_mind git branch (matching against each project's `branch:` field), as before: this is branch mode, reached from the setting by `simplex project use --clear`, then on the user's word `simplex project clean --all`, then `git checkout <branch>`. On `master` or `develop` with no setting, no project is active. A freshly initialized machine sits on `develop` (`bootstrap.sh` switches the clone there from `master`) and both stay project-free.

**Ref files are agent-agnostic.** `ref_file` is a single key, so that one file is read by every
agent — Claude Code, Codex, Cursor, Windsurf. The `CLAUDE.md.ref` name is conventional, not
functional, and there is no per-agent variant. Keep project **facts** in it (paths, git rules,
tech stack, meta-file handling, testing conventions) and fence anything agent-specific under a
heading that names the agent, e.g. `## Claude Code only — subagent delegation`, so other agents
skip it instead of attempting instructions for tools they don't have.

## Configuration

`database/config.json` is **local runtime state** — written during onboarding (`init.py`
flags, final step `init.py --mark-onboarded`), never committed. A fresh clone has no
config.json, which is exactly what routes agents into the SETUP.md onboarding flow.
Verify any checkout with `python3 src/utils/agent_skills/doctor.py`.

See [PRIVACY.md](PRIVACY.md) for exactly what this system stores (transcripts, token
usage, memories), where it lives, and how to remove it.

| Field | Type | Description |
|-------|------|-------------|
| `ticket_prefix` | string | Prefix for ticket IDs (e.g. `PROJ` → `PROJ-L1-001`) |
| `project_name` | string | Human-readable project name |
| `project_description` | string | Short description |
| `tech_stack` | string | Comma-separated tech stack |
| `onboarding_complete` | boolean | Set to `true` after initial onboarding |
| `work_dir` | string | One root for every delegated-work scratch folder (default: `<repo>/.work/` of the ticket's own checkout); set by hand |
| `clear_context_tokens` | integer | Context size from which the protocol gate asks for a hand-over note and `/clear` after a completed piece of work (default 500000); set by hand |

## Prerequisites

- Python 3.10+ — macOS: Apple's `/usr/bin/python3` is 3.9, so `brew install python@3.12` (or the python.org installer); Debian/Ubuntu: also `sudo apt install python3-venv`
- Git
- cron (optional — scheduled jobs; `scripts/setup_cron.sh`)
- `pip install -r requirements.txt` (required — includes fastembed for local semantic search; `bootstrap.sh` installs it into `venv/`)
- `pip install -e .` (required for the `simplex` CLI; editable install only; `bootstrap.sh` does it)
- `pip install openai` (optional — OpenAI embeddings fallback)

Install packages into the venv only (`venv/bin/python -m pip …`): Homebrew Python and Debian 12+/Ubuntu 23.04+ refuse system-wide pip installs (PEP 668 `externally-managed-environment`).

## Directory Structure

```
src/simplex_cli/             # installable `simplex` CLI (pip install -e .)
├── cli.py                   # thin dispatcher over the agent-skills tools
└── __main__.py              # `venv/bin/python -m simplex_cli` fallback (Windows: `venv/Scripts/python.exe -m simplex_cli`)

src/utils/agent_skills/
├── __init__.py
├── manifest.md              # Tool inventory
├── _common.py               # Shared paths (REPO_ROOT), CLI epilogue, migrations helper
├── init.py                  # Project bootstrapper (--mark-onboarded writes config.json)
├── doctor.py                # health checks; fresh-clone vs lost-config classification
├── backup_db.py             # SQLite online-backup of persistent DBs → database/backups/
├── git_commit.py            # Git wrapper; commit refuses a new file nothing uses (file gate)
├── file_sweep.py            # simplex files: unused-file scan, weekly queue, archive mover
├── push_guard.py            # PreToolUse hook: denies pushes of brain branches other than master/develop (and a master carrying testing/); in project repos every force-push and delete, a push to a remote other than `origin` or `--all`, and any push the ref file's `- Pushing:` line does not allow
├── pip_guard.py             # PreToolUse hook: refuses package installs into the brain's venv and --user / system-Python installs
├── rm_guard.py              # PreToolUse + PermissionRequest hook: denies a delete Claude Code would stop to ask about; in bypass mode denies any shell permission prompt
├── checklist_audit.py       # simplex checklist audit — pending checklist staleness
├── checklist_new.py         # simplex checklist new — scaffold a checklist, record it on the ticket
├── checklist_complete.py    # simplex checklist complete — review-round close (summary + completed/)
├── evidence_capture.py      # PostToolUse hook: edits, test/lint/build verdicts and commits → hooks.db
├── verification_stop.py     # Stop hook: [verify-gate] nag when code edits outlive the last passing test run
├── project_resolver.py      # Branch → project resolution, ticket DB routing
├── agent_office/            # simplex office — reader of Claude Code's per-agent files + local page/event server (up, down, status)
├── agent_bench.py           # simplex bench — sandboxed subagent model/effort benchmark (spends money; --dry-run/--self-test free)
├── agent_guard.py           # PreToolUse hook: refuses a launch that sets its own model/effort or has no definition file, a sized agent whose ticket has no size or the wrong one, another project's <project>-- agents and skills, or names a report file Claude Code refuses, logs launches, keeps report-only agents' Write-tool calls in a .work/ folder
├── review_package.py        # simplex review-package: the diff for a review as a file in <repo>/.work/<TICKET-ID>/
├── agent_usage.py           # simplex agents (launch log) and simplex cost (tokens per session, agent, ticket)
├── memory/
│   ├── memory_db.py         # SQLite CRUD
│   ├── memory_write.py      # Write to logs + DB (auto project:<name> tag)
│   ├── memory_read.py       # Manual dump: MEMORY.md + systems.md + daily logs; --id shows one entry
│   ├── memory_sync.py       # Regenerate MEMORY.md from DB
│   ├── session_digest.py    # Session-start context digest (UNAVAILABLE on failure)
│   ├── protocol_gate.py     # UserPromptSubmit hook: cadence/routing/delegation/clear demands
│   ├── memory_recall.py     # UserPromptSubmit hook: inject matching memory.db entries
│   ├── hook_state.py        # hooks.db: durable hook session state + event log + verification evidence + agent launch log
│   ├── distiller.py         # simplex distill: session summaries + memory candidates (manual)
│   ├── memory_retire.py     # simplex memory retire: close an entry that stopped being true
│   ├── memory_restore.py    # simplex memory restore: reverse a retirement
│   ├── memory_sweep.py      # weekly cron: retire proposal queue (simplex memory sweep --review/--approve/--reject)
│   ├── memory_tree.py       # memory tree library: nodes, keywords, links, automatic filing, the recall walk
│   ├── memory_tree_backfill.py # simplex memory tree draft/apply/maintain/address: building and growing the tree
│   ├── memory_tree_cli.py   # simplex memory tree show/add/move/merge/link/unlink/keywords
│   ├── recall_battery.py    # simplex memory battery: labelled recall cases under scoring variants V0-V6 (no spend)
│   ├── recall_eval.py       # simplex memory eval: real-message recall comparison, judge spends money
│   ├── hybrid_search.py     # BM25 + vector search
│   ├── semantic_search.py   # Vector similarity search
│   └── embed_memory.py      # Embeddings (local fastembed; OpenAI fallback)
├── tickets/
│   ├── ticket_db.py         # SQLite CRUD (per-project routing; closure guard, findings, merge)
│   ├── ticket_create.py     # CLI: create ticket
│   ├── ticket_list.py       # CLI: list tickets
│   ├── ticket_read.py       # CLI: read ticket
│   ├── ticket_update.py     # CLI: update ticket
│   ├── ticket_merge.py      # CLI: fold a ticket into the one it belongs to (--dry-run, --undo)
│   └── pretooluse_gate.py   # PreToolUse hook: warn-once ticket-before-edit gate
└── conversation/
    ├── conversation_db.py    # SQLite + FTS5 CRUD
    ├── conversation_ingest.py # JSONL parser (multi-source)
    ├── conversation_read.py  # CLI: search, list, session header/outline/windows
    └── conversation_purge.py # CLI: delete transcripts (see PRIVACY.md)
```

## Usage

All scripts run from the simplex_mind root via `python3 src/utils/agent_skills/...`.
With the venv active, every ticket, memory and health/backup command below, and the history ingest, search, stats and purge commands,
also has a `simplex` equivalent (`simplex ticket list`, `simplex memory search`,
`simplex history stats`, …) — run `simplex --help` for the full list. `conversation_read.py --action list-sessions` and `--action get-session` are script-path only. The git scripts are script-path only. `simplex digest`, `simplex init`, `simplex bench`, `simplex review-package`, `simplex agents` and `simplex cost` also exist. Script paths stay
canonical; the CLI is a convenience. `simplex` is installed into the repo's venv, so
activate it first (`source venv/Scripts/activate` on Windows Git Bash, `source venv/bin/activate`
elsewhere) or call it by path: `venv/bin/simplex` on macOS/Linux, `venv/Scripts/simplex.exe` on Windows.
On macOS/Linux, agent shells (Claude Code's included) do not activate the venv, so run the
`python3 src/...` commands below as `venv/bin/python src/...` there — see
[SETUP.md](SETUP.md#which-python-runs-the-tools).

### Health & maintenance
```bash
simplex doctor          # read-only health checks with remediation lines; exit 1 when degraded
simplex status          # compact read-only status page
simplex backup          # consistent snapshots of all persistent DBs → database/backups/<UTC>/
                        # (hooks.db excluded — regenerable runtime state, self-prunes at 90 days)
simplex history purge --older-than 90 --dry-run   # transcript retention (PRIVACY.md)
simplex files scan        # files nothing uses; simplex files review lists the weekly queue, files resolve settles it
simplex checklist audit   # pending manual-test checklists: closed-ticket citations, commits since verification
simplex agents --days 7   # the subagent launches the agent guard saw: type, ticket, model/effort, launched or refused
simplex cost              # tokens per session for the last 7 days, split main session and subagents; --session <id> or --ticket <ID> for one
simplex review-package --ticket <ID> --init   # scratch folder <repo>/.work/<ID>/ and the base; --base <sha> [--head <ref>] writes the diff file
simplex ci                # local CI for this machine's OS in a fresh clone; posts GitHub commit status local-ci/<os> (simplex ci status shows all three)
python3 src/utils/agent_skills/git_commit.py merge-master   # develop → master: local CI green on all three OSes, pytest first, strips develop-only testing/
```

### Review rounds (user-facing changes)
```bash
simplex ticket create --type feature --title "..." --user-facing      # flag it; the closure guard now needs a checklist + your marks
simplex checklist new --feature <slug> --ticket <ID> --covers <paths>   # testing/<date>/NN-<date>_<slug>-manual-tests.md, recorded on the ticket
simplex ticket update --id <ID> --status pending_user_verification      # digest shows the path under AWAITING YOUR CONFIRMATION
simplex checklist complete testing/<date>/NN-...-manual-tests.md --result "..." --tickets <IDs>   # after the _reviewed copy comes back
simplex ticket update --id <ID> --status done --user-confirmed "<the user's marks>"
```

### Session Start
```bash
python3 src/utils/agent_skills/memory/session_digest.py
```

### Memory
```bash
python3 src/utils/agent_skills/memory/memory_write.py --content "..." --type fact --importance 7
python3 src/utils/agent_skills/memory/memory_read.py --format markdown
python3 src/utils/agent_skills/memory/hybrid_search.py --query "..."   # Claude Code also recalls matching entries automatically per prompt (memory_recall.py hook)
python3 src/utils/agent_skills/memory/memory_sync.py
python3 src/utils/agent_skills/memory/memory_read.py --id 217   # one entry with its supersede chain
python3 src/utils/agent_skills/memory/memory_write.py --content "..." --type decision --supersedes 217   # replaces #217, closes it in the same transaction
simplex memory retire 217 --reason "..."    # close an entry that stopped being true (soft — nothing is deleted)
simplex memory restore 217 --reason "..."   # reverse a retirement
simplex memory sweep --review               # weekly retire proposal; --approve/--reject <id|all>, --review --json for the full content
simplex distill --dry-run --limit 2   # manual distiller: summary + memory candidates per quiet session; --review / --approve <id> / --reject <id>
```

### Tickets
```bash
python3 src/utils/agent_skills/tickets/ticket_create.py --type bug --origin user_report --title "..." --priority high   # warns on near-duplicate titles
python3 src/utils/agent_skills/tickets/ticket_list.py --status open
python3 src/utils/agent_skills/tickets/ticket_list.py --query "campfire"  # duplicate check: LIKE over title+description, all statuses, no cap
python3 src/utils/agent_skills/tickets/ticket_list.py --next 10   # the 10 open bugs to work next: critical > high > medium > low, oldest first
python3 src/utils/agent_skills/tickets/ticket_read.py --id PROJ-L1-001
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --status done
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --user-facing --checklist testing/2026-09-06/01-2026-09-06_x-manual-tests.md   # SIMP-D2-080 flags
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --finding "..." --found-by reviewer   # found while working the ticket: recorded on it, holds it open until resolved
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --resolve-finding 1 --as fixed
python3 src/utils/agent_skills/tickets/ticket_merge.py PROJ-L1-014 --into PROJ-L1-009 --dry-run   # fold a ticket into the one it belongs to; --undo reverses
python3 src/utils/agent_skills/tickets/ticket_create.py --type consideration --origin agent_found --subject placeholder-models --title "..."   # seen on placeholder content: recorded, not worked until it is replaced
```

### Hooks
The registered hooks run automatically via `.claude/settings.json` — no manual invocation: the SessionStart digest, the protocol gate, the memory-recall hook (`memory/memory_recall.py`), the PreToolUse ticket-gate (`tickets/pretooluse_gate.py`, warns once per session when a file edit starts with no ticket created or touched this session), the PreToolUse push guard (`push_guard.py`, denies pushes of brain branches other than `master`/`develop`, and in a registered project repo every force-push and delete, a push to a remote other than `origin` or `--all`, and any push the ref file's `- Pushing:` line does not allow), the PreToolUse pip guard (`pip_guard.py`, refuses package installs into the brain's venv and outside any venv), the PreToolUse and PermissionRequest rm guard (`rm_guard.py`, denies a delete Claude Code would stop to ask about, such as a wildcard after a variable or the working folder, and in bypass mode denies any shell permission prompt), the PreToolUse agent guard (`agent_guard.py`, refuses a subagent launch that sets its own model or effort or whose agent type has no definition file, and logs every launch), the PostToolUse evidence capture (`evidence_capture.py`), and the two Stop hooks — the `[verify-gate: …]` nag (`verification_stop.py`) and the transcript ingest.

### Conversation History
```bash
python3 src/utils/agent_skills/conversation/conversation_ingest.py
python3 src/utils/agent_skills/conversation/conversation_read.py --action search --query "..."
python3 src/utils/agent_skills/conversation/conversation_read.py --action search --query "git merge" --kind tool_use   # commands/paths; --kind tool_result for outputs
python3 src/utils/agent_skills/conversation/conversation_read.py --action list-sessions --query "campfire smoke"   # ranked by stored keywords
python3 src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <id>             # header + summary + outline; --full, --query "...", --around <uuid>
python3 src/utils/agent_skills/conversation/conversation_read.py --action stats
```

Ingestion also captures per-response API token usage into the `message_usage` table
(input/output/cache counts — including tool-call-only responses), so token accounting
survives Claude Code's ~30-day transcript cleanup. Lifetime totals + per-month breakdown
are included in `--action stats`. Each API response is counted once (a response is written as several transcript records; the repeats are stored flagged, never deleted), and subagent transcripts are ingested for their usage under the parent session; their messages are not stored. `simplex cost` shows tokens per session, per agent and per ticket. On a machine updated from before 2026-10-13, run `simplex history ingest --force` once so the figures of the transcripts still on disk are exact. A forced ingest re-reads every transcript still on disk, so a session removed with `simplex history purge` comes back unless its JSONL file was deleted first (PRIVACY.md).

Transcripts are stored verbatim — [PRIVACY.md](PRIVACY.md) documents exactly what is
collected and `conversation_purge.py` / `simplex history purge` deletes it by
project, age, or session (token usage preserved by default).

### Git
```bash
python3 src/utils/agent_skills/git_commit.py init      # only for a brand-new non-git folder; a clone needs nothing
python3 src/utils/agent_skills/git_commit.py commit -m "message"
python3 src/utils/agent_skills/git_commit.py status
python3 src/utils/agent_skills/git_commit.py merge-master   # develop → master with testing/ stripped
```

## Development

```bash
pip install -r requirements-dev.txt   # pytest + ruff (bootstrap.sh already installs it into venv/)
pytest                                # test suite (hermetic — temp DBs; the run fails if a test creates any *.db under database/; git runs with core.fsmonitor=false)
ruff check .                          # lint
```

CI runs locally on each machine, for its own OS: `simplex ci` clones HEAD into a temp
folder, runs ruff and pytest there with the machine's venv, runs `simplex doctor` on the
bare checkout and asserts it exits nonzero reporting a fresh clone, and with `--bootstrap`
runs `scripts/bootstrap.sh` twice (the re-run proves idempotence), requires a HEALTHY
`doctor.py`, and runs `scripts/readiness_check.sh`, which switches the fixture project
`tests/fixtures/readiness-project` on and off and requires doctor's project-layer lines both
ways (on macOS, Linux and Windows; it refuses unless the clone's machine is `C1`). The result is posted to GitHub as a commit status `local-ci/<macos|linux|windows>`
through `gh` (free; needs `gh auth login` once per machine), `simplex ci status` shows the
three, and `git_commit.py merge-master` refuses unless all three are green on develop's
commit. A commit that changes only `docs/**`, `testing/**` or top-level `*.md` files keeps
the marks of the newest commit before it that is green on all three. The cloud workflow (`.github/workflows/ci.yml`, ubuntu, macos and windows on Python
3.10 and 3.12) runs only by its manual button, because a private repo's Actions minutes are
billed (SIMP-L3-059).
