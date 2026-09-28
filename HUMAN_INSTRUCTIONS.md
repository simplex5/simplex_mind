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
>   ingest, subconscious recall, memory recall, the session-start digest, the protocol
>   gate, the ticket-gate, the push guard, evidence capture and the verify-gate. Nothing
>   errors — the features just never fire.
> - Every command in these docs is bash syntax. `source venv/Scripts/activate` has no cmd or
>   PowerShell equivalent, so **any** agent (Codex, Cursor, Windsurf included) needs Git Bash
>   to follow them.
>
> The commands below are otherwise written for Linux/macOS and **will fail on native Windows** —
> the venv layout and Python launcher differ. Follow
> [SETUP-WINDOWS.md](SETUP-WINDOWS.md) instead: `py` instead of `python3`,
> `venv/Scripts/activate` instead of `venv/bin/activate`, and Task Scheduler
> (`scripts/setup_windows_tasks.ps1`) instead of the cron job in Step 4.

---

## Prerequisites

- Python 3.10+
- Git — **on Windows this must be [Git for Windows](https://gitforwindows.org/)**, and you
  should work in Git Bash (see the callout above for why)
- An AI coding assistant (Claude Code, Codex, Cursor, Windsurf, or similar)

## Step 1 — Clone simplex_mind

Clone it **next to** your project repos, not inside one:

```bash
cd ~/projects          # or wherever you keep repos
git clone <repo-url> simplex_mind
```

Afterwards you should have `~/projects/simplex_mind/` sitting beside `~/projects/your-project/`.

## Step 2 — Create the virtual environment

```bash
cd simplex_mind
python3 -m venv venv
source venv/bin/activate   # bash/zsh — fish users: source venv/bin/activate.fish
pip install -r requirements.txt
pip install -e .           # installs the `simplex` CLI into the venv
```

With the venv active, `simplex doctor` verifies the whole installation and
`simplex --help` lists every command (`simplex ticket list`, `simplex memory search`, …).

**Windows:** don't run the above — see [SETUP-WINDOWS.md](SETUP-WINDOWS.md).

## Step 3 — Let your agent onboard the brain

Open your AI assistant **in the `simplex_mind` directory** and start a session:

- **Claude Code:** open Claude Code in `~/projects/simplex_mind`
- **Codex / Cursor / Windsurf:** open the folder with `AGENTS.md` loaded

**You don't need a magic command.** The agent checks for `database/config.json` at the start of
every session; if it's missing or onboarding isn't marked complete, it runs the onboarding flow
in [SETUP.md](SETUP.md) automatically. If it doesn't, say `run onboarding` and point it at
`SETUP.md`. (`config.json` is local state, never committed — a fresh clone not having one is
what triggers onboarding.) To check any machine's health at any time:

```bash
python3 src/utils/agent_skills/doctor.py
```

Onboarding asks for your project's path, name, ticket prefix, and goals, then writes
`projects.yaml` (local config — gitignored, never committed) and the project's reference file.

## Step 4 — Conversation history and weekly jobs

**Claude Code: nothing to do.** Ingestion runs automatically via a Stop hook in
`.claude/settings.json` after every response.

**Other agents: the cron job is required, not optional** — they have no hook system, so this is
the only thing keeping your conversation history. Claude Code users may still want it as a
safety net for crashed sessions:

```bash
crontab -e
# Add (adjust the path if simplex_mind isn't at ~/projects/simplex_mind):
# cron's PATH is minimal and cron does not expand $HOME here: replace /home/YOU/.local/bin with the
# directory printed by  dirname "$(command -v claude)"  (the weekly audit needs the claude CLI).
# One entry per line: crontab has no line continuation. Untested on Linux/macOS (SIMP-D2-131).
PATH=/usr/local/bin:/usr/bin:/bin:/home/YOU/.local/bin
*/5 * * * * ~/projects/simplex_mind/venv/bin/python ~/projects/simplex_mind/src/utils/agent_skills/conversation/conversation_ingest.py >> ~/projects/simplex_mind/logs/conversation_ingest.log 2>&1
0 4 * * 0 ~/projects/simplex_mind/venv/bin/python ~/projects/simplex_mind/src/utils/agent_skills/subconscious/subconscious_audit.py >> ~/projects/simplex_mind/logs/subconscious_audit.cron.log 2>&1
30 4 * * 0 ~/projects/simplex_mind/venv/bin/python ~/projects/simplex_mind/src/utils/agent_skills/memory/memory_sweep.py >> ~/projects/simplex_mind/logs/memory_sweep.cron.log 2>&1
```

**Windows:** run `scripts/setup_windows_tasks.ps1` instead — it registers the equivalent
Task Scheduler jobs (per-user, no admin required).

> This step turns on verbatim transcript storage — your prompts and the agent's responses are
> saved to a local database. [PRIVACY.md](PRIVACY.md) lists exactly what is collected, where
> it lives (stored locally; the weekly subconscious audit sends recent prompts to the model
> provider to label them — PRIVACY.md says how to stop it), and how to delete any of it.

---

## Step 5 — Check it actually worked

With the venv active, from the `simplex_mind` directory:

```bash
simplex doctor
```

This runs a battery of health checks — databases, config, hooks, search index, venv — and prints a
one-line fix for anything broken. Expect `RESULT: HEALTHY` or `RESULT: HEALTHY with N warning(s)`
(exit 0). A fresh setup may warn `subconscious audit: never run`, `memory sweep: never run`
(both clear after the first weekly run) and `git identity` (see SETUP-WINDOWS.md).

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
- **Which project is active is derived from the git branch** in `simplex_mind`. To switch
  projects, `git checkout <branch>` — or the friendlier `simplex project use <name>`
  (`simplex project list` shows the registered projects with the active one starred), which
  looks the branch up for you. On `master` or `develop`, no project is active.
- **To add another project**, see [Adding a Project](README.md#adding-a-project) — one brain
  serves all of them.
- **To snapshot your data** (memories, tickets, conversation history): `simplex backup`
  copies every persistent database to a timestamped folder under `database/backups/`
  (hooks.db is excluded — regenerable runtime state that self-prunes at 90 days).
  (The JSON queues and caches under `database/memory/` — audit labels, your approved trigger
  overlay, distiller and sweep queues — are not included; copy them by hand if you want them.)
- **When the agent changes something you use** (a command, the digest, a report), it hands
  you a checklist under `testing/<date>/` with `[ ]` boxes, exact commands and expected
  output. Run it, mark the boxes, paste what you saw, and send it back as
  `<name>_reviewed.md`. The ticket cannot close until you do; the session digest lists what
  is waiting under AWAITING YOUR CONFIRMATION with the file path.
- **`simplex` needs the venv active** in every new terminal: `source venv/Scripts/activate`
  (Git Bash on Windows) or `source venv/bin/activate` (Linux/macOS); the prompt then starts
  with `(venv)`. Otherwise call it by path, e.g. `venv/Scripts/simplex.exe doctor`.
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

- Run agent scripts with `python3` on Linux/macOS, or `py` on Windows
  (see [SETUP-WINDOWS.md](SETUP-WINDOWS.md))
- simplex_mind is a **sibling** of your project repos — it does not go inside them
- `CLAUDE.md` and `AGENTS.md` can coexist: the same tooling, worded for different agents.
  Your agent reads whichever applies to it.

### Semantic memory search

Runs fully locally via `fastembed`, installed by Step 2 — no API key, no extra setup.

Optional OpenAI fallback instead of the local model:

```bash
pip install openai
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```
