# Using Hermes Agent with simplex_mind

This guide explains how to connect [Hermes Agent](https://hermes-agent.nousresearch.com/docs)
to `simplex_mind` on the main `develop` branch, what gets wired into `~/.hermes/`, how subagent
roles stay in sync, and how to check or undo the setup. For remaining differences between Hermes
Agent and Claude Code, see [HERMES-GAPS.md](HERMES-GAPS.md).

## Quick start (for humans)

You run Hermes directly from your main `simplex_mind` folder on `develop` — no second branch or
linked worktree is needed.

### Fresh clone (one step)

On Windows, install the [SETUP-WINDOWS.md](../SETUP-WINDOWS.md) prerequisites first and run bash
commands in **Git Bash** (using `venv/Scripts/python.exe` wherever examples below say
`venv/bin/python`).

1. **Clone `simplex_mind` beside your project folders and open Hermes in it:**
   ```bash
   git clone <repo-url> ~/projects/simplex_mind
   cd ~/projects/simplex_mind
   hermes --tui    # or: hermes — then type: initialize
   ```
   When you type `initialize` inside Hermes, `scripts/bootstrap.sh` detects `HERMES_SESSION_ID`
   and runs `scripts/hermes_setup.py --apply` automatically in step 9 (`--no-hermes` skips it).
   From a plain terminal instead of inside Hermes, pass `--hermes`:
   ```bash
   scripts/bootstrap.sh --machine L1 --hermes
   ```
2. **Restart Hermes inside `~/projects/simplex_mind`** (not inside a project folder):
   ```bash
   cd ~/projects/simplex_mind
   hermes --tui    # or: hermes
   ```
3. **Verify it is healthy:**
   ```bash
   venv/bin/simplex doctor            # Windows: venv/Scripts/simplex.exe doctor
   ```
   You should see `hermes hooks`, `hermes relay`, `hermes settings`, `hermes plugin`, and
   `hermes widget` all print `OK`.

### Already-initialized checkout

If another CLI already initialized `~/projects/simplex_mind` (`venv/` and databases already exist),
wire Hermes in one command and then open `hermes --tui` inside `~/projects/simplex_mind`:

```bash
# macOS / Linux:
venv/bin/python scripts/hermes_setup.py --apply
# Windows (Git Bash):
venv/Scripts/python.exe scripts/hermes_setup.py --apply
```

## Wire it (one command)

`scripts/hermes_setup.py` reads the canonical wiring list in
`src/utils/agent_skills/hermes_bridge/wiring.py` and updates your Hermes home directory
(`~/.hermes`, or `$HERMES_HOME`, or `%LOCALAPPDATA%\hermes` on Windows):

```bash
venv/bin/python scripts/hermes_setup.py            # dry run: prints every planned change, writes nothing
venv/bin/python scripts/hermes_setup.py --apply    # backs up config.yaml, links plugin + widget, writes config
venv/bin/python scripts/hermes_setup.py --remove   # removes the brain's entries and links (keeps your own hooks)
```

A second `--apply` prints `OK nothing to change`. Pass `--force` to replace an existing plugin
folder or differing widget file (the existing copy is moved to `~/.hermes/simplex-backups/`,
never deleted).

What `--apply` sets up, in order:
1. **Delegation plugin:** links `~/.hermes/plugins/simplex` to
   `src/utils/agent_skills/hermes_bridge/delegation/` (symlink on macOS/Linux, directory junction
   on Windows, or a copy when links are unavailable).
2. **Statusline widget:** links `~/.hermes/tui-widgets/simplex.mjs` to
   `src/utils/agent_skills/hermes_bridge/tui_widgets/simplex.mjs` (a copy if file links are
   unavailable; re-run `--apply` after pulling widget changes).
3. **Config (`~/.hermes/config.yaml`)** — backed up first to
   `~/.hermes/simplex-backups/config.yaml.<UTC>` and restored automatically if any write fails:
   - `hooks:` entries for the brain adapters in `src/utils/agent_skills/hermes_bridge/` (with their
     matchers, timeouts, and `fail_closed` flags; any hooks you added yourself stay first) plus
     `hooks_auto_accept: true`.
   - `skills.trusted_project_dirs` containing this checkout and `skills.project_discovery: true` so
     Hermes loads `.hermes/skills/`.
   - `plugins.enabled` containing `simplex` (removed from `plugins.disabled`) and
     `delegation.backend: simplex`.
   - `context_file_max_chars: 100000` so the entire `AGENTS.md` fits in context, and
     `hooks.output_spill.max_chars: 20000`.
   Values are written via `hermes config set` / `unset` when `hermes` is on `PATH` (preserving
   comments and key order), or via PyYAML otherwise (the backup keeps comments).

## Optional `simplex doctor` checks

Because Hermes support is optional on `develop`, `simplex doctor` does not complain if you never
wire Hermes:
- **When Hermes is not wired:** `check_hermes` prints a single `OK` line:
  `hermes: not wired (optional)`.
- **When any brain Hermes wiring exists** (or `$HERMES_HOME` / `config.yaml` is unreadable):
  `simplex doctor` reports five lines — `hermes hooks`, `hermes relay`, `hermes settings`,
  `hermes plugin`, and `hermes widget` — with exact `--apply` remedies if anything drifts or is
  missing.

## The hooks

Each adapter in `src/utils/agent_skills/hermes_bridge/` translates Hermes's hook payload, calls the
standard brain script, and returns the response shape Hermes expects. Hermes shows injected text to
the model on **`pre_llm_call`**; before a tool runs (`pre_tool_call`), it can only block;
`pre_verify` can only ask the model to keep working.

| Hermes event | Adapters, in order | What reaches the model |
|---|---|---|
| `pre_llm_call` | `session_digest_adapter.py` (first turn), `protocol_gate_adapter.py`, `memory_recall_adapter.py`, `project_relay_adapter.py` | the digest, gate demands, recalled memories, queued markers, project context |
| `pre_tool_call` | `private_data_guard_adapter.py` (first, on path-taking tools), `ticket_gate_adapter.py` (file/MCP edits), `quick_loop_guard_adapter.py` (Quick-mode same-check circuit breaker), `push_guard_adapter.py` + `pip_guard_adapter.py` (`terminal`, `fail_closed`), `delegate_adapter.py` (`delegate_task` + `rule_guard` launch check), `write_boundary_adapter.py` (`write_file`/`patch`, `.work/`-only boundary for read-only report subagents), `rule_guard_adapter.py` (`terminal`, `write_file`, `patch`), `project_relay_adapter.py` | a block with its reason; for `delegate_task`, the role's instructions added to each task |
| `post_tool_call` | `evidence_capture_adapter.py` (`write_file`, `patch`, `execute_code`, `terminal`, `read_file`, `mcp__.*`), `project_relay_adapter.py` | nothing directly; edits and test runs go to `hooks.db`, markers wait for the next prompt |
| `pre_verify` | `verify_gate_adapter.py`, `project_relay_adapter.py` | "keep working" once after unverified code edits |
| `subagent_stop` | `project_relay_adapter.py` | queued project-hook markers on the next prompt (observe-only) |
| `on_session_end` | `ingest_adapter.py`, `doctor_stop_adapter.py` | copies the turn into `conversation_history.db`; queues `[doctor: ...]` for the next prompt after brain work |

Notes:
- **Recent turns:** `memory_recall` and `protocol_gate` read recent turns from a small transcript
  cache the bridge writes under `database/hermes_bridge/transcripts/`.
- **Per-session project (`SIMP-D1-260`):** Hermes has no hook-to-shell environment channel, so each
  Hermes session tracks its own active project in `database/hooks.db` (`hermes_project`, keyed by
  `HERMES_SESSION_ID`), independent of `database/config.json`'s shared `active_project` setting.
  A new session starts on the brain (no project). Running `simplex project use <name>` (or
  `--clear`) inside a Hermes session switches **only that session** immediately and keeps the
  shared setting untouched. A compacted, branched, or reset session inherits its parent's project,
  and a delegated child follows its parent's project live and cannot switch.
  Start `hermes` from a plain terminal, not from inside a Claude Code shell (an inherited
  `CLAUDE_PID` causes shell commands to take the Claude Code path while hooks follow Hermes).
- **Command working directory:** Hermes keeps a session's cwd in memory, so `push_guard`,
  `pip_guard`, and `private_data_guard` evaluate shell commands in every candidate folder tracked
  for the session and block if any blocks.
- **Fail open:** broken adapters print nothing and exit `0` (except `push_guard` and `pip_guard`,
  which `fail_closed: true` blocks if killed or unable to resolve a folder); broken brain scripts
  queue a `[... degraded ...]` marker for the next prompt.

## The statusline widget

`simplex.mjs` docks a brain statusline above the Hermes TUI status bar (`hermes --tui`; `/simplex`
toggles it, and it opens automatically when the TUI starts):
- `PROJECT`: the Hermes session's active project (from `hooks.db`), how it was resolved, and the
  brain's current git `BRANCH`.
- `CREDITS`: Nous balance, daily spend, and estimated days left (shown when Hermes runs from a
  git install with its own venv and account data is readable).
- `TICKETS`, `DONE`, `AWAITING YOU`: live counts from that project's `tickets.db` (or the brain's
  when no project is active).

It requires `python3` (or `py`/`python` on Windows) and `git` on `PATH`, plus the brain hooks in
`~/.hermes/config.yaml` (which tell the widget where `simplex_mind` lives). After pulling a
change to `simplex.mjs`, restart the Hermes TUI to pick it up.

## Agent roles and skills

Subagent roles for `delegate_task` live in `.hermes/agents/<role>.md` and skills live in
`.hermes/skills/` (the canonical skill files for `delegated-work`, `checklist-pass`,
`checklist-authoring`, and `pixelbrowse`, plus generated project skills):

- **Role sync (`simplex agents sync`):** `src/utils/agent_skills/hermes_agents.py` (wrapped by
  `scripts/hermes_roles.py` and invoked alongside Antigravity sync by `simplex agents sync`)
  generates all 14 brain role files in `.hermes/agents/` directly from `.claude/agents/*.md` and
  `.hermes/model_map.json`, rewriting Claude Code tool/skill references to Hermes tools and
  pinning `provider`, `model`, and `reasoning_effort` (`minimal`, `low`, `medium`, or `high` —
  never `xhigh`, `max`, or `ultra`).
- **Verify sync:** run `venv/bin/simplex agents sync --check` (or
  `venv/bin/python scripts/hermes_roles.py --check`) to check that `.hermes/agents/` matches
  `.claude/agents/` and `.hermes/model_map.json`.
- **Local per-project model overrides:** create a gitignored `.hermes/model_map.local.json` file
  with `project_default_rules` or `project_role_overrides` keys if you want different models for
  generated `<project>--<role>` agents on one machine without touching committed files.
- **Project roles and skills:** `simplex project use <name>` emits gitignored
  `.hermes/agents/<project>--<role>.md` and `.hermes/skills/<project>--<proc>/` beside
  `.claude/` and `.agents/`; `simplex project clean <name>|--all` removes them.
- **Delegation syntax:** pass roles inside `tasks: [{"goal": "<TICKET-ID> ...", "agent": "<role>"}]`
  (a top-level `agent` parameter is refused because Hermes drops it). `delegate_adapter.py`
  enforces ticket sizes (`S`/`M`/`L`), `fast:` marks on prototypers, and rule 420 reads, and
  logs every launch to `database/hooks.db` (`simplex agents`).

## Check it works

- `venv/bin/simplex doctor`: `hermes hooks`, `hermes relay`, `hermes settings`, `hermes plugin`,
  and `hermes widget` all print `OK`.
- `hermes hooks list`: `config.yaml` parses and lists the brain adapters.
- `hermes --tui`: the dock above the status bar shows `PROJECT` and `TICKETS`.
- **Live hook events in `database/hooks.db`:**
  ```bash
  venv/bin/python -c "import sqlite3; [print(*r) for r in sqlite3.connect('database/hooks.db').execute('select session_id, hook, outcome, created_at from hook_events order by id desc limit 20')]"
  ```
- **Smoke-test one adapter directly:**
  ```bash
  echo '{"hook_event_name":"pre_tool_call","session_id":"smoke","cwd":"'"$PWD"'","tool_name":"terminal","tool_input":{"command":"git push origin some-feature"},"extra":{}}' \
    | venv/bin/python src/utils/agent_skills/hermes_bridge/push_guard_adapter.py
  ```
  Expected output: `{"action": "block", "message": "..."}`.

## Undo

Run:
```bash
venv/bin/python scripts/hermes_setup.py --remove
```
This removes the brain entries from `~/.hermes/config.yaml` and unlinks the plugin and widget
(user files are never deleted), or you can restore the backup `--apply` wrote under
`~/.hermes/simplex-backups/config.yaml.<UTC>`.

## Migrating from an old `develop-hermesTUI` worktree

If you previously ran Hermes from a separate `develop-hermesTUI` worktree
(`~/projects/simplex_mind-hermes`) with database symlinks and a `hermes_sync.py` cron job:

1. Update your main `~/projects/simplex_mind` checkout on `develop` (and ensure its `venv/` is
   up to date).
2. Re-wire Hermes from `~/projects/simplex_mind` so `~/.hermes/` points to the main checkout:
   ```bash
   cd ~/projects/simplex_mind
   venv/bin/python scripts/hermes_setup.py --apply
   ```
3. If you installed the old daily `scripts/hermes_sync.py` cron job, remove that line from your
   crontab (`crontab -e`).
4. Start `hermes` inside `~/projects/simplex_mind` and run `venv/bin/simplex doctor` to confirm
   all five `hermes` lines show `OK`.
5. Remove the old worktree when you no longer need it:
   ```bash
   git -C ~/projects/simplex_mind worktree remove ~/projects/simplex_mind-hermes
   ```
   (If you deleted the folder manually, run `git -C ~/projects/simplex_mind worktree prune`.)
