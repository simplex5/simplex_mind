all you need to do is open your CLI of choice copy the repo URL and tell it to clone it and initialize it. that's it don't get overwhelmed with all the shit below. 

# Getting Started (for humans)

**simplex_mind is a brain repo for AI coding agents** — it gives them persistent memory,
ticket tracking, conversation history that survives transcript cleanup, and a consistent
commit/reporting protocol. It sits **alongside** your project repos as a sibling, never inside
them, and one brain serves all your projects.

This page is the quick start. Jump straight to the [Quick Cheat Sheet](#quick-cheat-sheet) once
installed, see [README.md](README.md) for architecture and details, and [SETUP.md](SETUP.md) for the
onboarding flow your agent follows.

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

## Quick Cheat Sheet

Everything below is **what you actually type to your AI** (start your AI CLI inside `simplex_mind`,
not inside a project folder). You don't need to memorize `simplex` CLI commands — your AI runs them.

### Starting & switching projects

| What you want | What you type | What happens |
|---|---|---|
| Start a session | `cd ~/projects/simplex_mind && agy` *(or `claude` / `hermes`)* | Opens your AI with a short **Latest** briefing (project, tickets, what's waiting on you) |
| Check active project | `what project are we on` | Shows which project this session is currently tied to |
| Switch to a project | `switch to my-project` | Loads that project's tickets, memory, and ref file *(in Claude Code, type `/clear` right after)* |
| Back to brain default | `change to simplex default` | Clears the project so this session works on `simplex_mind` itself |
| Register a new project | `add a project` | Walks you through adding a project folder once |

### Controlling how the AI works (4 modes)

| What you want | What you type | What happens |
|---|---|---|
| Build it now *(default)* | `fix the login button` | **Quick mode:** builds directly; your word closes the ticket (pauses after 3 failed retries) |
| High-stakes / reviewed work | `careful: refactor the database` | **Careful mode:** separate builder + reviewer agents, plus a manual test checklist for you |
| Find cause before editing | `debug: why is checkout crashing` | **Debug mode:** finds and shows you the root cause before changing any file |
| Just discuss / ask | `talk: SQLite or Postgres?` | **Talk mode:** answers only — no edits, no tickets |

### Everyday work & tickets

| What you want | What you type | What happens |
|---|---|---|
| Pick up where you left off | `continue` or `resume from the RESUME line` | Resumes the unfinished task from your last hand-over note |
| Save a bug or idea for later | `make a ticket for <thing>` | Logs it in that project's ticket DB so it isn't forgotten |
| See what needs your OK | `what's waiting on me?` | Lists finished fixes waiting for your confirmation |
| Close a confirmed fix | `that works, close it` | Records your confirmation and closes the ticket |
| Save a lasting rule | `remember that I prefer <rule>` | Saves it to memory so future sessions follow it |

### Health, memory, visuals & git

| What you want | What you type | What happens |
|---|---|---|
| Health check | `run doctor` | Checks databases, hooks, config, and repo health |
| Back up your data | `back up the databases` | Snapshots tickets, memory, and chat history to `database/backups/` |
| Clean up old memories | `review the memory sweep` | Shows stale/duplicate memories in a table for your yes/no (nothing is deleted) |
| Debug memory recall | `memory audit on` *(or `off`)* | Turns live memory-recall diagnostics on/off for this session |
| Live subagent visualizer | `office up` *(or `office down`)* | Opens/closes the local pixel-art view of running subagents |
| Visual ticket/memory UI | `simplex-dashboard` *(in a terminal)* | Opens the optional local browser dashboard (`dashboard/bin/install` once first) |
| Push your project code | `git push` *(in your project folder)* | **You run this yourself** — agents are blocked from pushing project repos without permission |

---

## What happens from here

You do **not** need to memorize or type `simplex` commands — just tell your AI what you want in
plain language and it runs the brain tools for you. (If you ever want to run commands directly in a
terminal, activate the venv and see [README.md](README.md#usage).)

### Day-to-day experience
- **Always start your AI CLI in `simplex_mind`**, never inside a project folder.
  - Every new session opens with a short **Latest** summary: active project, latest tickets, what's waiting on you, and where you left off.
- **Ask the AI to handle brain admin** in plain English ("add a project", "check health", "show open tickets", "back up the databases", "review the memory sweep").
- **What you normally run yourself:** launching your AI CLI, optionally opening the local dashboard, and pushing your own project repos (`git push`) — agents are blocked from pushing project repos unless you explicitly allow it.

### Switching projects
- **Just tell your AI:** `"switch to my-project"` or `"switch back to simplex default"` (one brain serves every project; see [Adding a Project](README.md#adding-a-project) to register more).
  - **Antigravity CLI & Hermes:** switches only that tab/session right away without touching your other open tabs (Antigravity tabs also remember their project across `/clear` and `/resume`).
  - **Claude Code:** after the AI switches the project, type `/clear` in that tab to load the new project.
  - **Isolation:** each session uses only its active project's tickets, ref file, agents, and skills.

### Four work modes
Every reply ends with a footer showing the active **mode** and **project** (full rules in `AGENTS.md` / `CLAUDE.md`, section Modes):
- **`Quick` (default):** just ask — the AI builds directly, you try it, and your word in chat closes the ticket (if the same check fails 3 times in a row, it pauses and asks how you want to proceed).
- **`careful: ...`** — delegates to separate builder and reviewer subagents (papers stay in gitignored `<repo>/.work/<TICKET-ID>/`), and hands you a checklist for changes you can see or run.
- **`debug: ...`** — finds and shows you the root cause before editing anything.
- **`talk: ...`** — discussion and answers only; no edits, no tickets.

### Confirming fixes & checklists
- **User-reported bugs stay open until you confirm:** passing tests never close a bug you reported — your word does.
- **Checklists (`Careful` mode):** the AI runs every step it can first, then hands you a checklist under `testing/<date>/` for what only you can verify; mark what passed or failed and return it (or mark it in the browser dashboard).

### Memory, backups & optional dashboard
- **Memory & cleanup:** the AI records decisions and preferences as you work; once a week it shows a table of stale or duplicate memories for your yes/no (nothing is deleted — ask anytime to restore a retired memory).
- **Turning old chats into memory:** ask your AI to distill past sessions when you want older conversations turned into memory proposals (manual only; nothing is saved until you approve).
- **Backups:** tell your AI `"back up the databases"` anytime to snapshot memories, tickets, and history to `database/backups/`.
- **Browser dashboard (optional, local-only):** visual UI over tickets, memory, checklists, and history — [dashboard/README.md](dashboard/README.md).
  - Install once: `dashboard/bin/install` (not run by `bootstrap.sh`).
  - Start anytime: `simplex-dashboard` (`Ctrl-C` stops it).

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
