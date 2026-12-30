# SETUP-WINDOWS.md: simplex_mind on Native Windows

Windows companion to [SETUP.md](SETUP.md). Windows uses the same installer as macOS and
Linux, `scripts/bootstrap.sh`, run in **Git Bash** (installed with Git for Windows): install
the prerequisites below, then follow SETUP.md → *Initialize*. Antigravity CLI runs its hooks
natively on Windows via `cmd /c` + `venv/Scripts/python.exe` (`.agents/hooks.json`); Claude Code
uses Git Bash for its hooks (`.claude/settings.json`); Hermes Agent (optional) is wired
automatically into `$HERMES_HOME` (`%LOCALAPPDATA%\hermes`) by `scripts/bootstrap.sh` when you
run `initialize` inside `hermes` (`HERMES_SESSION_ID` set) or pass `--hermes` (`--no-hermes`
skips it), and on an already-initialized checkout via
`venv/Scripts/python.exe scripts/hermes_setup.py --apply` in Git Bash (see
[docs/hermes-setup.md](docs/hermes-setup.md)).

---

## Prerequisites

1. **Git for Windows**: https://gitforwindows.org/
   (the same project as the `git-scm.com` Windows download — either link gets you there)
   Required. It provides Git Bash for running `scripts/bootstrap.sh` and bash commands in these
   docs (`source venv/Scripts/activate` has no cmd or PowerShell equivalent).
   **If you use Claude Code and Git is installed anywhere other than `C:\Program Files\Git`**
   (custom drive, portable install), Claude Code cannot find bash on its own — PATH is not
   consulted — and every `"shell": "bash"` hook fails with "requires bash but Git Bash was not
   found". Point it at bash explicitly in your **user-level** `~/.claude/settings.json`
   (machine-specific — never in the repo's committed settings):
   ```json
   {
     "env": {
       "CLAUDE_CODE_GIT_BASH_PATH": "F:\\Program Files\\Git\\bin\\bash.exe"
     }
   }
   ```
   Restart the session afterwards; hook config is snapshotted at session start.

   `simplex bench` cannot see that settings entry (its child sessions load project
   settings only). Run from a plain terminal with Git installed elsewhere, it finds
   `bash.exe` beside the `git` on your PATH, or refuses to spend. If it refuses, export
   the variable in that shell first:
   `export CLAUDE_CODE_GIT_BASH_PATH="F:\Program Files\Git\bin\bash.exe"` (your own path).
2. **Python 3.10+ from python.org** (3.11 recommended): https://www.python.org/downloads/windows/
   Keep the **"py launcher"** component selected in the installer (it is on by
   default). The installer finds Python through it (`py -3.13` … `py -3`).
   Do NOT rely on the `python3` command; on Windows that name is usually the
   Microsoft Store redirect stub, not a real interpreter.
3. **An AI coding CLI**: e.g. Antigravity CLI (`agy`), or another supported CLI (Codex, Cursor,
   Windsurf, Hermes, Claude Code).

## Interpreter convention

The requirements live in the venv only, so the tools run with the venv's interpreter:
wherever `SETUP.md`, `AGENTS.md`, `CLAUDE.md`, or other docs say `python3` or `venv/bin/python`,
type `venv/Scripts/python.exe` (or `python` in a terminal where `source venv/Scripts/activate` ran).
`py` is the system Python: the installer uses it only to build the venv. The committed hooks select
the interpreter themselves: `.agents/hooks.json` (Antigravity CLI) invokes
`venv/Scripts/python.exe` directly via `cmd /c` on Windows (`venv/bin/python` via `sh -c` on
Linux/macOS); `.claude/settings.json` uses `venv/Scripts/python.exe`, else `py`, on Windows
(SIMP-L3-050).

## Install

In Git Bash, clone the repo and start your AI CLI in it:

```bash
cd ~/projects            # Git Bash maps ~ to C:\Users\<you>
git clone <remote> simplex_mind
cd simplex_mind
agy                      # or your AI CLI (e.g. hermes, claude) — then type: initialize
```

Then SETUP.md's [Initialize](SETUP.md#initialize-macos-linux-windows) runs as on any machine:
the agent asks its two questions and runs `scripts/bootstrap.sh --machine <ID>` (for example
`--machine D2` for a second desktop). Without an agent, run that line yourself in Git Bash (add
`--hermes` to wire Hermes Agent from a plain terminal).

What differs on Windows:

- **Python:** found through the py launcher, never a bare `python3` (often the Microsoft Store
  stub); `--python /path/to/python.exe` overrides.
- **venv:** `venv/Scripts/python.exe` (not `venv/bin/python`); `simplex.exe` lands in
  `venv/Scripts/`.
- **Scheduled jobs:** Windows has no cron. Step 8 runs
  `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1`, which
  registers per-user Task Scheduler tasks (no admin, idempotent): `SimplexMind-Ingest` (every
  5 min, the crash-recovery safety net; the **Stop hook** remains the primary ingest path) and
  `SimplexMind-MemorySweep` (Sunday 04:30 weekly retire proposal for memory.db, a pending queue
  you approve in-session). The script also unregisters the task of a retired job it finds,
  the old `SimplexMind-Autotune`, so re-running it cleans up a machine set up earlier.
  All run the venv's `pythonw.exe` windowless and log to `logs/`. `--no-cron` skips the
  step; run the same `powershell` line later. Skipping it is
  acceptable: ingest still works via the Stop hook; the sweep then runs only by
  hand (`venv/Scripts/python.exe src/utils/agent_skills/memory/memory_sweep.py`).
- **Hermes Agent wiring (optional):** Step 9 runs `venv/Scripts/python.exe scripts/hermes_setup.py --apply`
  automatically when `HERMES_SESSION_ID` is set or `--hermes` is passed (`--no-hermes` skips it;
  warns and continues if `%LOCALAPPDATA%\hermes\config.yaml` does not exist yet).
- **Hooks, agent guard, scratch folder:** the same as on macOS/Linux (SETUP.md, "What the repo's hook and agent settings change"). The scratch folder is `.work\<TICKET-ID>\` inside the repository the ticket belongs to.

Then the projects: a new one with SETUP.md [Add a project](SETUP.md#add-a-project), one already
used on another machine with
[Use an existing project on this machine](SETUP.md#use-an-existing-project-on-this-machine).

## Verify the installation

For overall health, `simplex doctor` is the one-shot check; the installer runs it as its last
step. Its first line reads `simplex_mind doctor — N checks` (N grows with the memory stores): read-only
subsystem checks (databases, each memory store, ref-file sizes, transcript ingest discovery and freshness, hooks including `agy hooks` and `agy tab anchor`, repo consistency and `file_index.db`, venv drift, git identity, the active project and what was generated for it, the `gh` login `simplex ci` needs, the weekly
memory-sweep state, statusline copies including `agy statusline`, the memory tree, project repos with unpushed commits, master free of the develop-only `testing/` tree) with a
one-line fix per failure, exit 1 when
degraded. Expect `RESULT: HEALTHY` or `RESULT: HEALTHY with N warning(s)` (exit 0). A fresh
setup may warn `memory sweep: never run` (clears after the
first weekly run) or `local ci: gh not found / not logged in` (only `simplex ci` needs it; clears after `gh auth login`). `simplex` lives in the repo venv: `source venv/Scripts/activate` in Git Bash
(`venv\Scripts\Activate.ps1` in PowerShell) once per terminal, or run
`venv\Scripts\simplex.exe` by path — a bare `simplex` outside the venv is `command not found`. The transcript-ingest check below is the one
Windows-specific piece worth verifying separately. (Transcripts are stored
verbatim — see [PRIVACY.md](PRIVACY.md) for what is collected and how to remove it.)

### Transcript ingest

`conversation_ingest.py` discovers transcripts from **Antigravity 2.0, CLI, and IDE**
(`~/.gemini/antigravity{,-cli,-ide}/brain/<id>/.system_generated/logs/transcript_full.jsonl` /
`transcript.jsonl`, plus titles from `annotations/<id>.pbtxt`), **Claude Code**
(`~/.claude/projects/`, matched by reading the `cwd` field inside each file rather than guessing
Windows path encoding), and **Hermes Agent** (`%LOCALAPPDATA%\hermes\state.db` or
`$HERMES_HOME/state.db` via `hermes_ingest.py`). Verify it works:

1. Have at least one short session in the `simplex_mind` directory.
2. Run:
   ```bash
   venv/Scripts/python.exe src/utils/agent_skills/conversation/conversation_ingest.py --dry-run
   ```
3. Confirm it reports at least 1 file processed and 1 session. Zero everything
   means discovery found no matching transcript folder: check that
   `~/.gemini/antigravity{,-cli,-ide}/brain/` (or `~/.claude/projects/`) contains session transcripts for
   this repo, then open a ticket.

After updating a checkout from before 2026-10-13, run `venv/Scripts/python.exe src/utils/agent_skills/conversation/conversation_ingest.py --force` once (or `simplex history ingest --force` with the venv active): the stored token figures of transcripts still on disk become exact, and `simplex cost` stops refusing. It re-reads every transcript on disk, so sessions removed with `simplex history purge` come back unless their upstream transcript files were deleted.

### Statusline (optional)

- **Antigravity CLI (`agy`)**: in Git Bash, `cp scripts/agy_statusline.sh ~/.gemini/antigravity-cli/statusline.sh`, then add `"statusLine": {"command": "bash ~/.gemini/antigravity-cli/statusline.sh"}` to `~/.gemini/antigravity-cli/settings.json`. Uses `py` (no `jq` needed), makes no network call, and keeps its state/cache files in `%LOCALAPPDATA%\Temp`.
- **Claude Code (optional)**: `cp scripts/statusline.sh ~/.claude/statusline.sh`, then add `"statusLine": {"type": "command", "command": "bash ~/.claude/statusline.sh"}` to `~/.claude/settings.json`.
- **Hermes Agent (optional)**: installed automatically by `scripts/bootstrap.sh` when run inside Hermes or with `--hermes`; otherwise in Git Bash, `venv/Scripts/python.exe scripts/hermes_setup.py --apply` installs `simplex.mjs` into `%LOCALAPPDATA%\hermes\tui-widgets\` (see [docs/hermes-setup.md](docs/hermes-setup.md)).
After pulling a change to the Antigravity or Claude script, copy it again (`simplex doctor` checks sync); for Hermes, restart the TUI.

### Dashboard (optional)

In Git Bash, in the simplex_mind checkout: `dashboard/bin/install` once (it puts a small wrapper script in `~/bin` and prints the PATH line to add when that folder is not on your PATH), then `simplex-dashboard` starts the local browser dashboard and opens the browser; Ctrl-C stops it. The installer does not set it up. [dashboard/README.md](dashboard/README.md) lists what differs off Linux (the Captures screen's Delete refuses on Windows; the screenshot folder watched by default is `~/Pictures/Screenshots`).

## Known Windows limitations

- Scheduled tasks run only while the user is logged on (per-user tasks, interactive
  token). Missed runs fire at next opportunity (`StartWhenAvailable`).
- The statusline's state file lives in `%LOCALAPPDATA%\Temp` instead of `/tmp` (see "Statusline" above).
