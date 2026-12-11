# Getting Started (for humans)

**simplex_mind is a brain repo for AI coding agents** — it gives them persistent memory,
ticket tracking, conversation history that survives transcript cleanup, and a consistent
commit/reporting protocol. It sits **alongside** your project repos as a sibling, never inside
them, and one brain serves all your projects.

This page is the quick start. See [README.md](README.md) for what it does and how it's
structured, and [SETUP.md](SETUP.md) for the onboarding flow your agent follows.

> ### On Windows? Read this first.
> **Install [Git for Windows](https://gitforwindows.org/) and use Git Bash as your shell.**
> This is required, not a preference — it is what provides the bash environment the whole
> system assumes:
>
> - The hooks in `.claude/settings.json` declare `bash` as their shell and detect Windows by
>   matching `uname -s` against `MINGW*`/`MSYS*`/`CYGWIN*`. Without Git Bash they **cannot run
>   at all**, which silently disables every registered hook in Claude Code — conversation-history
>   ingest, memory recall, the session-start digest, the protocol
>   gate, the ticket-gate, the push guard, the pip guard, the rm guard, the agent guard, the private-data guard, the rule guard, evidence capture, the verify-gate,
>   the doctor line after brain work and the project relay (a project's own hooks). Nothing
>   errors — the features just never fire.
> - Every command in these docs is bash syntax. `source venv/Scripts/activate` has no cmd or
>   PowerShell equivalent, so **any** agent (Codex, Cursor, Windsurf included) needs Git Bash
>   to follow them.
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
- An AI coding assistant (Claude Code, Codex, Cursor, Windsurf, or similar)
- cron (optional; Linux/macOS scheduled jobs — Step 4; Windows uses Task Scheduler)

## Step 1 — Clone simplex_mind

Clone it **next to** your project repos, not inside one:

```bash
cd ~/projects          # or wherever you keep repos
git clone <repo-url> simplex_mind
```

Afterwards you should have `~/projects/simplex_mind/` sitting beside `~/projects/your-project/`.

## Step 2 — Initialize

Open Claude Code **in the `simplex_mind` directory** and type `initialize`:

```bash
cd ~/projects/simplex_mind
claude            # then type: initialize
```

The agent asks two questions — your machine ID (`L1` = laptop 1, `D1` = desktop 1; unique
per computer) and whether to install the scheduled jobs (recommended; cron, or Task Scheduler on
Windows) — then runs `scripts/bootstrap.sh`. That one script switches
the fresh clone from `master` to `develop`, builds the `venv/` (requirements + the `simplex`
CLI), writes `projects.yaml`, creates the databases, downloads the embedding model, installs the
scheduled jobs and runs the health check. Success ends with `RESULT: HEALTHY with N warning(s)` (Step 5 lists the warnings a new machine shows)
and `simplex_mind is initialized on machine L1`.

**Then quit Claude Code and start `claude` again in the repo.** The hooks and the session
digest must start from the new state; after the restart the digest no longer says
`ONBOARDING INCOMPLETE`.

**Codex / Cursor / Windsurf, or no agent:** run the installer yourself (pick one line; in Git Bash
on Windows) — it is idempotent, so re-running it repairs a half-finished setup:

```bash
cd ~/projects/simplex_mind
scripts/bootstrap.sh --machine L1                  # cron: yes
scripts/bootstrap.sh --machine L1 --no-cron        # skip cron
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

**Claude Code: nothing to do.** Ingestion runs automatically via a Stop hook in
`.claude/settings.json` after every response.

**Other agents: the cron job is required, not optional** — they have no hook system, so this is
the only thing keeping your conversation history. Claude Code users may still want it as a
safety net for crashed sessions. `bootstrap.sh` installs it unless you passed `--no-cron`; to
add or change it later:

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

This runs a battery of health checks — databases, config, hooks, venv — and prints a
one-line fix for anything broken. Expect `RESULT: HEALTHY` or `RESULT: HEALTHY with N warning(s)`
(exit 0). A fresh setup may warn `memory sweep: never run`
(clears after the first weekly run), `local ci: gh not found / not logged in` (only `simplex ci` needs it; clears after `gh auth login`) and `claude code: verified against <version>, installed <newer>` (your Claude Code is newer than the version the hooks and the ingester were last checked against).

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

- **Start every session in `simplex_mind`**, not in your project folder. The agent reads the
  session digest, works out which project is active, and loads that project's instructions.
- **Which project is active:** the local `active_project` setting when one is set, otherwise
  the git branch in `simplex_mind` (branch mode). `simplex project use <name>` writes the setting
  and generates the project's agents, skills and MCP servers from its manifest, beside those of
  projects generated before (it refuses a project whose old brain branch still carries more than its
  systems.md section). Each session uses only its own project's agents and skills: the others are
  listed but refused, and a branch-mode session uses none. `simplex project use --clear` clears the setting only; it, or
  `simplex project use <other>`, is all leaving a project needs. `simplex project clean <name>` (or `--all`) removes
  generated files, only right before a `git checkout` of a brain branch and on your word; it refuses while a session
  of that project was active in the last 24 hours unless `--user-confirmed "<your words>"` is passed. A tab (one running Claude Code) keeps its
  project across `/clear`: to switch a tab, run the command inside it (`! simplex project use <name>`, or ask the
  agent), then `/clear`. The same command in a separate terminal changes only what new sessions start on; a fresh
  `claude` starts on the last project switched to, and a session with no project keeps none. In branch mode, `git checkout <branch>` switches projects as before; the way back to
  it is `simplex project use --clear`, then on your word `simplex project clean --all`, then `git checkout <branch>`.
  `simplex project list` shows the setting and the registered projects with the active one
  starred. On `master` or `develop` with no setting, no project is active; a freshly
  initialized machine works on `develop` (`bootstrap.sh` switches the clone there).
- **To add another project**, see [Adding a Project](README.md#adding-a-project) — one brain
  serves all of them.
- **To snapshot your data** (memories, tickets, conversation history): `simplex backup`
  copies every persistent database to a timestamped folder under `database/backups/`
  (hooks.db is excluded — regenerable runtime state that self-prunes at 90 days).
  (The JSON queues under `database/memory/` — the distiller and sweep queues — are not
  included; copy them by hand if you want them.)
- **Every task runs in one of four modes.** Quick is the default: the agent builds it, you try
  it, and your word in chat closes the ticket. Start a message with `careful:`, `debug:` or
  `talk:` (the word, then a colon) to change it; the footer of every reply names the mode in
  use. CLAUDE.md, section Modes, has the rules.
- **In careful mode, when the agent changes something you use** (a command, the digest, a report), it hands
  you a checklist under `testing/<date>/` with `[ ]` boxes, exact commands and expected
  output. The agent runs the steps it can first; you do the rest, mark the boxes, paste what you saw, and send it back as
  `<name>_reviewed.md`. The ticket cannot close until you do; the session digest lists what
  is waiting under AWAITING YOUR CONFIRMATION with the file path.
- **The dashboard (optional)** is a local browser page over your tickets, memory, checklists and
  conversation history, served to this computer only. Run `dashboard/bin/install` once, then
  `simplex-dashboard` starts it and opens the browser; Ctrl-C in that terminal stops it. Its
  checklist runner shows the marks the agent's pass left and lets you mark your own steps there
  instead of in the file (it writes the `<name>_reviewed.md` copy). `bootstrap.sh` does not
  install it; [dashboard/README.md](dashboard/README.md) has the steps.
- **When the agent hands work to subagents**, a guard hook refuses agent types that have no definition file (the built-in `Explore`, `Plan` and `claude-code-guide` are allowed), and briefs, reports and review diffs go to `<repo>/.work/<TICKET-ID>/` in the repository the ticket belongs to, a folder git ignores; delete a ticket's folder when its work is done. The Superpowers plugin, if you have it, is switched off for sessions in this repo by `.claude/settings.json`.
- **`simplex` needs the venv active** in every new terminal: `source venv/Scripts/activate`
  (Git Bash on Windows) or `source venv/bin/activate` (Linux/macOS); the prompt then starts
  with `(venv)`. Otherwise call it by path: `venv/bin/simplex doctor` (Linux/macOS) or
  `venv/Scripts/simplex.exe doctor` (Windows).
- **To turn old conversations into memory**: `simplex distill --limit 1` summarises one
  finished session with a model call and queues memory *candidates*; review with
  `simplex distill --review`, then `--approve <id>` / `--reject <id>`. Nothing is written
  until you approve, and it never runs on its own.
- **Old memories are retired, never deleted.** Once a week the memory sweep proposes entries
  to retire (facts whose tickets all closed, older duplicates, stale events); your agent shows
  you the proposal as a table and nothing is retired until you say so. `simplex memory
  restore <ID> --reason "..."` brings any retired entry back.

---

## Notes

- Docs write agent scripts as `python3 src/...`. On Linux/macOS run them as
  `venv/bin/python src/...` (or `python` with the venv active); on Windows run them as
  `venv/Scripts/python.exe src/...` (see [SETUP-WINDOWS.md](SETUP-WINDOWS.md))
- simplex_mind is a **sibling** of your project repos — it does not go inside them
- `CLAUDE.md` and `AGENTS.md` can coexist: the same tooling, worded for different agents.
  Your agent reads whichever applies to it.

### Semantic memory search

Runs fully locally via `fastembed`, installed by Step 2 (`bootstrap.sh`) — no API key, no extra setup.

Optional OpenAI fallback instead of the local model:

```bash
pip install openai   # with the venv active
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```
