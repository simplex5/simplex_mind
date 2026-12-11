# SETUP-WINDOWS.md: simplex_mind on Native Windows

Windows companion to [SETUP.md](SETUP.md). Windows uses the same installer as macOS and
Linux, `scripts/bootstrap.sh`, run in **Git Bash** (installed with Git for Windows): install
the prerequisites below, then follow SETUP.md → *Initialize*. Claude Code also uses Git Bash
to run its shell commands and hooks on Windows, so one shell covers everything.

---

## Prerequisites

1. **Git for Windows**: https://gitforwindows.org/
   (the same project as the `git-scm.com` Windows download — either link gets you there)
   Required. It provides Git Bash, which Claude Code uses as its shell and hook
   runner on Windows. Without it Claude Code falls back to PowerShell and the
   committed hooks will not work.
   Non-Claude agents (Codex, Cursor, Windsurf) need it too: every command in these
   docs is bash syntax, and `source venv/Scripts/activate` has no cmd or PowerShell
   equivalent.
   **If Git is installed anywhere other than `C:\Program Files\Git`** (custom
   drive, portable install), Claude Code cannot find bash on its own — PATH is
   not consulted — and every `"shell": "bash"` hook fails with
   "requires bash but Git Bash was not found". Point it at bash explicitly in
   your **user-level** `~/.claude/settings.json` (machine-specific — never in
   the repo's committed settings):
   ```json
   {
     "env": {
       "CLAUDE_CODE_GIT_BASH_PATH": "F:\\Program Files\\Git\\bin\\bash.exe"
     }
   }
   ```
   Restart Claude Code afterwards; hook config is snapshotted at session start.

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
3. **Claude Code**: install per https://code.claude.com/docs/en/setup

## Interpreter convention

The requirements live in the venv only, so the tools run with the venv's interpreter:
wherever SETUP.md, CLAUDE.md, or other docs say `python3` or `venv/bin/python`, type
`venv/Scripts/python.exe` (or `python` in a terminal where `source venv/Scripts/activate` ran).
`py` is the system Python: the installer uses it only to build the venv. The committed hooks
in `.claude/settings.json` select the interpreter themselves: `venv/Scripts/python.exe` when it
exists, else `py` on Windows; `venv/bin/python`, else `python3`, on Linux/macOS (SIMP-L3-050).

## Install

In Git Bash, clone the repo and start Claude Code in it:

```bash
cd ~/projects            # Git Bash maps ~ to C:\Users\<you>
git clone <remote> simplex_mind    # clones master (stable)
cd simplex_mind
claude                   # then type: initialize
```

Then SETUP.md's [Initialize](SETUP.md#initialize-macos-linux-windows) runs as on any machine:
the agent asks its two questions and runs `scripts/bootstrap.sh --machine <ID>` (for example
`--machine D2` for a second desktop). Without an agent, run that line yourself in Git Bash.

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
- **Agent guard, plugin switch, scratch folder:** the same as on macOS/Linux (SETUP.md, "What the repo's settings change in Claude Code"). The scratch folder is `.work\<TICKET-ID>\` inside the repository the ticket belongs to.

Then the projects: a new one with SETUP.md [Add a project](SETUP.md#add-a-project), one already
used on another machine with
[Use an existing project on this machine](SETUP.md#use-an-existing-project-on-this-machine).

## Verify the installation

For overall health, `simplex doctor` is the one-shot check; the installer runs it as its last
step. Its first line reads `simplex_mind doctor — N checks` (N grows with the memory stores): read-only
subsystem checks (databases, each memory store, transcript ingest discovery and freshness, the installed Claude Code version against the last one checked, hooks, venv drift, git identity, the active project and what was generated for it, the `gh` login `simplex ci` needs, the weekly
memory-sweep state, the statusline copy against the repo's, the memory tree, project repos with unpushed commits, master free of the develop-only `testing/` tree) with a
one-line fix per failure, exit 1 when
degraded. Expect `RESULT: HEALTHY` or `RESULT: HEALTHY with N warning(s)` (exit 0). A fresh
setup may warn `memory sweep: never run` (clears after the
first weekly run), `local ci: gh not found / not logged in` (only `simplex ci` needs it; clears after `gh auth login`) and `claude code: verified against <version>, installed <newer>` (your Claude
Code is newer than the version the hooks and the ingester were last checked against). `simplex` lives in the repo venv: `source venv/Scripts/activate` in Git Bash
(`venv\Scripts\Activate.ps1` in PowerShell) once per terminal, or run
`venv\Scripts\simplex.exe` by path — a bare `simplex` outside the venv is `command not found`. The transcript-ingest check below is the one
Windows-specific piece worth verifying separately. (Transcripts are stored
verbatim — see [PRIVACY.md](PRIVACY.md) for what is collected and how to remove it.)

### Transcript ingest

Claude Code names its transcript folders under `~/.claude/projects/` with an
undocumented encoding on Windows, so simplex_mind does not guess it: on Windows,
`conversation_ingest.py` *discovers* the right folders by reading the `cwd`
field inside the transcripts themselves. Verify it works:

1. Have at least one short Claude Code conversation in the simplex_mind directory.
2. Run:
   ```bash
   venv/Scripts/python.exe src/utils/agent_skills/conversation/conversation_ingest.py --dry-run
   ```
3. Confirm it reports at least 1 file processed and 1 session. Zero everything
   means discovery found no matching transcript folder: check that
   `~/.claude/projects/` exists and contains a folder with `.jsonl` files whose
   `cwd` matches this repo's path, then open a ticket.

After updating a checkout from before 2026-10-13, run `venv/Scripts/python.exe src/utils/agent_skills/conversation/conversation_ingest.py --force` once (or `simplex history ingest --force` with the venv active): the stored token figures of transcripts still on disk become exact, and `simplex cost` stops refusing. It re-reads every transcript on disk, so sessions removed with `simplex history purge` come back unless their JSONL files were deleted.

### Statusline (optional)

In Git Bash: `cp scripts/statusline.sh ~/.claude/statusline.sh`, then add `"statusLine": {"type": "command", "command": "bash ~/.claude/statusline.sh"}` to your user-level `~/.claude/settings.json`. The script uses `py` and keeps its state and cache files in `%LOCALAPPDATA%\Temp`. After pulling a change to it, copy it again. The Antigravity CLI (`agy`) port is `scripts/agy_statusline.sh`; its live copy is `~/.gemini/antigravity-cli/statusline.sh`.

### Dashboard (optional)

In Git Bash, in the simplex_mind checkout: `dashboard/bin/install` once (it puts a small wrapper script in `~/bin` and prints the PATH line to add when that folder is not on your PATH), then `simplex-dashboard` starts the local browser dashboard and opens the browser; Ctrl-C stops it. The installer does not set it up. [dashboard/README.md](dashboard/README.md) lists what differs off Linux (the Captures screen's Delete refuses on Windows; the screenshot folder watched by default is `~/Pictures/Screenshots`).

## Known Windows limitations

- Scheduled tasks run only while the user is logged on (per-user tasks, interactive
  token). Missed runs fire at next opportunity (`StartWhenAvailable`).
- The statusline's state file lives in `%LOCALAPPDATA%\Temp` instead of `/tmp` (see "Statusline" above).
