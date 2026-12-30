# Getting Started (for humans)

**simplex_mind is a brain repo for AI coding agents** — it gives them persistent memory,
ticket tracking, conversation history that survives transcript cleanup, and a consistent
commit/reporting protocol. It sits **alongside** your project repos as a sibling, never inside
them, and one brain serves all your projects.

This page is the quick start. See [README.md](README.md) for what it does and how it's
structured, and [SETUP.md](SETUP.md) for the onboarding flow your agent follows.

> ### On Windows? Read this first.
> **Install [Git for Windows](https://gitforwindows.org/) and use Git Bash for setup and bash commands.**
>
> - The installer (`scripts/bootstrap.sh`) and bash commands in these docs use bash syntax (`source venv/Scripts/activate` has no cmd or PowerShell equivalent), so **every** CLI needs Git for Windows installed.
> - **Antigravity CLI (`agy`)** runs its `.agents/hooks.json` hooks natively on Windows via `cmd /c` + `venv/Scripts/python.exe` (and falls back to `sh -c` on macOS/Linux).
> - **Claude Code**, if you use it, requires Git Bash for its `.claude/settings.json` hooks; without Git Bash those hooks silently fail to fire.
> - **Hermes Agent**, if you use it, is wired automatically into `$HERMES_HOME` (`%LOCALAPPDATA%\hermes` on Windows) when you run `initialize` inside `hermes` or pass `--hermes` to `scripts/bootstrap.sh`; on an already-initialized checkout, run `venv/Scripts/python.exe scripts/hermes_setup.py --apply` in Git Bash (see [docs/hermes-setup.md](docs/hermes-setup.md)).
>
> Install the [SETUP-WINDOWS.md](SETUP-WINDOWS.md) prerequisites (Git for Windows, Python from
> python.org with the py launcher), then follow the steps below in Git Bash: the installer is the
> same `scripts/bootstrap.sh` on every OS. What differs on Windows: the venv is
> `venv/Scripts/` (`venv/Scripts/python.exe`, `venv/Scripts/activate`) instead of `venv/bin/`,
> and the scheduled jobs are Task Scheduler tasks (`scripts/setup_windows_tasks.ps1`) instead of
> the cron job in Step 4.

---

## Prerequisites

- Python 3.10+ — **macOS:** Apple's `/usr/bin/python3` is 3.9, too old: `brew install python@3.12`
  (or the python.org installer). **Debian/Ubuntu:** also `sudo apt install python3-venv`
- Git — **on Windows this must be [Git for Windows](https://gitforwindows.org/)**, and you
  should work in Git Bash (see the callout above for why)
- An AI coding CLI (Antigravity CLI, Codex, Cursor, Windsurf, Hermes, Claude Code, or similar)
- cron (optional; Linux/macOS scheduled jobs — Step 4; Windows uses Task Scheduler)

## Step 1 — Clone simplex_mind

Clone it **next to** your project repos, not inside one:

```bash
cd ~/projects          # or wherever you keep repos
git clone <repo-url> simplex_mind
```

Afterwards you should have `~/projects/simplex_mind/` sitting beside `~/projects/your-project/`.

## Step 2 — Initialize

Open your AI CLI (`agy`, `claude`, or `hermes`) **in the `simplex_mind` directory** and type `initialize`:

```bash
cd ~/projects/simplex_mind
agy               # or claude / hermes — then type: initialize
```

The agent asks two questions — your machine ID (`L1` = laptop 1, `D1` = desktop 1; unique
per computer) and whether to install the scheduled jobs (recommended; cron, or Task Scheduler on
Windows) — then runs `scripts/bootstrap.sh`. That one script switches
the fresh clone to `develop`, builds the `venv/` (requirements + the `simplex`
CLI), writes `projects.yaml`, creates the databases, downloads the embedding model, installs the
scheduled jobs, wires Hermes automatically when run from inside `hermes` (`HERMES_SESSION_ID`
detected; `--no-hermes` skips it), and runs the health check. Everything stays on the same
`develop` branch — no second branch or worktree is needed. Success ends with
`RESULT: HEALTHY with N warning(s)` (Step 5 lists the warnings a new machine shows)
and `simplex_mind is initialized on machine L1`.

**Then restart your AI CLI in the repo.** The hooks and the session
digest must start from the new state; after the restart the digest no longer says
`ONBOARDING INCOMPLETE` (and in `hermes --tui`, the `simplex` statusline widget and hooks are active).

**Hookless CLIs (Codex / Cursor / Windsurf), or manual install:** run the installer yourself (pick one line; in Git Bash
on Windows) — it is idempotent, so re-running it repairs a half-finished setup:

```bash
cd ~/projects/simplex_mind
scripts/bootstrap.sh --machine L1                  # cron: yes
scripts/bootstrap.sh --machine L1 --no-cron        # skip cron
scripts/bootstrap.sh --machine L1 --hermes         # also wire Hermes from a plain terminal
```

**Adding Hermes to an already-initialized checkout:** if another CLI already initialized
`simplex_mind`, wire Hermes once without re-running bootstrap (see
[docs/hermes-setup.md](docs/hermes-setup.md)):

```bash
# macOS / Linux:
venv/bin/python scripts/hermes_setup.py --apply
# Windows (Git Bash):
venv/Scripts/python.exe scripts/hermes_setup.py --apply
```

If it stops with `bootstrap: FAILED — …`, the line names the fix; see
[SETUP.md#troubleshooting](SETUP.md#troubleshooting).

**Windows:** the same lines, in Git Bash; [SETUP-WINDOWS.md](SETUP-WINDOWS.md) says what differs.

## Step 3 — Add your project

After initialize the agent offers to add a project (or just say `add a project`). Give it the
project's path (e.g. `~/projects/my-project`); it asks for a name, ticket prefix and goals, registers the
project in `projects.yaml` with `simplex project add` (local config, gitignored, never committed; no
simplex_mind branch) and writes the project's reference file in the project's own folder. The full flow
is [SETUP.md#add-a-project](SETUP.md#add-a-project). Brain-only is a complete setup; projects
can be added any time.

## Step 4 — Conversation history and weekly jobs

**Antigravity CLI, Claude Code, and Hermes Agent: nothing extra to do.** Ingestion runs
automatically after every response or session end (via `.agents/hooks.json`, `.claude/settings.json`,
or `~/.hermes/config.yaml`), capturing Antigravity 2.0/CLI/IDE, Claude Code, and Hermes `state.db`
transcripts.

**Other CLIs (Codex, Cursor, Windsurf): the scheduled job is required** — they have no hook system,
and hooked CLIs still benefit from it as a safety net for crashed sessions. `bootstrap.sh` installs
it unless you passed `--no-cron`; to add or change it later:

```bash
# pick one:
scripts/setup_cron.sh                 # every 5 min history ingest + Sunday memory sweep
scripts/setup_cron.sh --print         # show the block, change nothing
scripts/setup_cron.sh --remove        # remove it
```

It writes one managed block into your crontab and leaves every other line alone.

**Windows:** `bootstrap.sh` registers the equivalent Task Scheduler jobs instead (per-user, no
admin required). To add or change them later, run
`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1`.

> This step turns on verbatim transcript storage — your prompts and the agent's responses are
> saved to a local database. [PRIVACY.md](PRIVACY.md) lists exactly what is collected, where
> it lives (stored locally), and how to delete any of it.

---

## Step 5 — Check it actually worked

With the venv active, from the `simplex_mind` directory:

```bash
simplex doctor
```

This runs a battery of health checks — databases, config, hooks (`agy hooks`, `.claude` hooks,
and `hermes` checks when wired — `hermes: not wired (optional)` otherwise), venv — and prints a
one-line fix for anything broken. Expect `RESULT: HEALTHY` or `RESULT: HEALTHY with N warning(s)`
(exit 0). A fresh setup may warn `memory sweep: never run`
(clears after the first weekly run) or `local ci: gh not found / not logged in` (only `simplex ci` needs it; clears after `gh auth login`).

Then see the digest your agent gets at session start:

```bash
python3 src/utils/agent_skills/memory/session_digest.py
```

You should see open tickets, recent decisions, active systems and recent commits.

Finally confirm semantic search is live:

```bash
python3 src/utils/agent_skills/memory/hybrid_search.py --query "test"
```

If it reports `keyword_only (semantic backend unavailable)`, `fastembed` didn't install into the
venv — activate the venv and re-run `pip install -r requirements.txt`.

## What happens from here

### Daily workflow
- **Launch from `simplex_mind`**, never inside a project folder — the agent reads the digest, detects the active project, and loads its ref file.
- **Activate the venv** in each new terminal (or call `simplex` by path):
  - Linux/macOS: `source venv/bin/activate` (or `venv/bin/simplex <cmd>`)
  - Windows (Git Bash): `source venv/Scripts/activate` (or `venv/Scripts/simplex.exe <cmd>`)
- **Add more projects** any time via [Adding a Project](README.md#adding-a-project) — one brain serves all of them.

### Projects & switching
- **Check active project:** `simplex project list` (stars the active one; `develop` with no project active = brain-only).
- **Switch or leave a project:** `simplex project use <name>` (generates that project's agents, skills, and MCP servers) or `simplex project use --clear`.
  - **Antigravity CLI & Hermes:** each session tracks its own project in `database/hooks.db` (`agy_project` / `hermes_project`); `simplex project use <name>` switches only that session live without touching `database/config.json` or other tabs (Antigravity tabs also persist across `/clear` and `/resume` via `agy_tab`).
  - **Claude Code:** run `! simplex project use <name>` inside the tab, then `/clear` (tabs keep their project across `/clear`).
  - **Hookless CLIs:** follow `database/config.json` on the next fresh session.
  - **Isolation:** each session can use only its own project's generated agents and skills; others are refused.
- **Clean generated files** (only right before a `git checkout` of a legacy brain branch, on your word): `simplex project clean <name>` or `--all` (add `--user-confirmed "<words>"` if a session used that project within 24 h).

### Work modes & QA
- **Four modes** (reply footer always names the active mode and `project:` — full rules in `AGENTS.md` / `CLAUDE.md`, section Modes):
  - **`Quick` (default):** agent builds directly; your word in chat closes the ticket (`quick_loop_guard` pauses code edits after 3 consecutive failures of the same check in one turn).
  - **`careful:`** sized delegated work + independent review + manual-test checklists for user-facing changes.
  - **`debug:`** root cause shown before any edit.
  - **`talk:`** answers only — no edits, no tickets.
- **Checklists (`Careful` mode):** saved under `testing/<date>/`; agent runs what it can first, you finish and return `<name>_reviewed.md` (listed under `AWAITING YOUR CONFIRMATION` in the digest until closed).
- **Subagents:** guard hooks enforce defined roles (`.agents/agents/`, `.claude/agents/`, `.hermes/agents/`; built-in `Explore`, `Plan`, `browser`, `image-generator` allowed) and model pinning (`.agents/model_map.json` on Antigravity CLI); briefs, reports, and diffs live in gitignored `<repo>/.work/<TICKET-ID>/`.

### Optional tools & upkeep
- **Browser dashboard (optional, local-only):** covers tickets, memory, checklists (writes `<name>_reviewed.md`), and history — [dashboard/README.md](dashboard/README.md).
  - Install once: `dashboard/bin/install` (not run by `bootstrap.sh`).
  - Run: `simplex-dashboard` (`Ctrl-C` stops it).
- **Backups:** `simplex backup` snapshots all persistent DBs to `database/backups/` (excludes regenerable `hooks.db` and the JSON queues under `database/memory/`).
- **Distill old chats (manual, spends money):** `simplex distill --limit 1` → `simplex distill --review` → `--approve <id>` / `--reject <id>` (never runs automatically).
- **Memory retirement (never deleted):** weekly sweep proposes stale/closed/duplicate entries in a table for your approval; undo anytime with `simplex memory restore <ID> --reason "..."`.

---

## Notes

- Docs write agent scripts as `python3 src/...`. On Linux/macOS run them as
  `venv/bin/python src/...` (or `python` with the venv active); on Windows run them as
  `venv/Scripts/python.exe src/...` (see [SETUP-WINDOWS.md](SETUP-WINDOWS.md))
- simplex_mind is a **sibling** of your project repos — it does not go inside them
- `AGENTS.md` and `CLAUDE.md` coexist: the same tooling and rules, read by whichever CLI you use
  (Antigravity CLI also loads `.agents/rules/agents-overflow-*.md` automatically so `AGENTS.md` is
  never truncated).
- Hermes Agent setup, TUI widget, and runtime differences: [docs/hermes-setup.md](docs/hermes-setup.md)
  and [docs/HERMES-GAPS.md](docs/HERMES-GAPS.md).

### Semantic memory search

Runs fully locally via `fastembed`, installed by Step 2 (`bootstrap.sh`) — no API key, no extra setup.

Optional OpenAI fallback instead of the local model:

```bash
pip install openai   # with the venv active
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```
