# SETUP-WINDOWS.md: simplex_mind on Native Windows

Windows companion to [SETUP.md](SETUP.md). `scripts/bootstrap.sh` is macOS/Linux only: on
Windows, follow SETUP.md → *Initialize* → "What bootstrap.sh runs (manual equivalent)" step
by step, applying the substitutions below. Everything here assumes **Git Bash** (installed with Git for
Windows) as the working shell. Claude Code also uses Git Bash to run its shell
commands and hooks on Windows, so one shell covers everything.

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
   default). The hooks and this guide invoke Python as `py` on Windows.
   Do NOT rely on the `python3` command; on Windows that name is usually the
   Microsoft Store redirect stub, not a real interpreter.
3. **Claude Code**: install per https://code.claude.com/docs/en/setup

## Interpreter convention

Wherever SETUP.md, CLAUDE.md, or other docs say `python3`, type `py` instead.
The committed hooks in `.claude/settings.json` already select the right
interpreter automatically (`venv/bin/python` on Linux/macOS, falling back to `python3`; `py` on Windows).

## Clone, identity, virtual environment

```bash
cd ~/projects            # Git Bash maps ~ to C:\Users\<you>
git clone <remote> simplex_mind    # clones master (stable)
cd simplex_mind
git config user.name "simplex5"
git config user.email "dev@simplex5.com"
py -m venv venv
source venv/Scripts/activate       # Windows venv layout (not venv/bin/activate)
pip install -r requirements.txt
pip install -e .                   # installs simplex.exe into venv/Scripts/
```

With the venv active, `simplex doctor` verifies the installation. Outside the
venv, `venv/Scripts/simplex` or `py -m simplex_cli` (with `src` on PYTHONPATH)
work as fallbacks.

**Git identity:** The house convention is `simplex5 <dev@simplex5.com>`; doctor warns on
any other identity (ignore that if this is your own fork). Set it before the first commit.

Where SETUP.md references `venv/bin/python` or `venv/bin/pip`, the Windows
equivalents are `venv/Scripts/python.exe` and `venv/Scripts/pip.exe`.

## Onboarding differences

Run SETUP.md's *Initialize* manual equivalent (then *Add a project* for each project) with
these changes:

- **Branch:** `git checkout develop` as on macOS/Linux.
- **Machine identifier (`projects.yaml`):** use this machine's ID (e.g. `D2` for a second
  desktop) as the top-level `machine:` key, next to `projects: {}`.
- **venv:** `py -m venv venv`, then `venv/Scripts/python.exe -m pip install -r requirements.txt -r requirements-dev.txt -e .`
- **Cron (`scripts/setup_cron.sh`):** Windows has no cron. The Task Scheduler equivalents are set up
  with one command (per-user, no admin, idempotent; requires the venv from above):
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\setup_windows_tasks.ps1
  ```
  This registers `SimplexMind-Ingest` (every 5 min — crash-recovery safety net; the
  **Stop hook** remains the primary ingest path), `SimplexMind-SubconsciousAudit`
  (Sunday 04:00 weekly subconscious miss audit — at most 5 headless `claude -p` calls
  per run, trigger proposals you approve in-session) and `SimplexMind-MemorySweep`
  (Sunday 04:30 weekly retire proposal for memory.db — a pending queue you approve
  in-session). It also unregisters the old `SimplexMind-Autotune` task, which the audit
  replaced. All run the venv's `pythonw.exe` windowless and log to `logs/`. Skipping this is
  acceptable: ingest still works via the Stop hook; the audit and the sweep would then
  only run manually (`py src/utils/agent_skills/subconscious/subconscious_audit.py`,
  `py src/utils/agent_skills/memory/memory_sweep.py`).
- **Verify (last step):** identical on Windows — `py src/utils/agent_skills/doctor.py`
  (or `simplex doctor` with the venv active). Expect `RESULT: HEALTHY` or
  `RESULT: HEALTHY with N warning(s)` (exit 0). A fresh setup may warn
  `subconscious audit: never run`, `memory sweep: never run` (both clear after the first
  weekly run), `claude code: verified against <version>, installed <newer>` (your Claude Code is newer than the version the hooks and the ingester were last checked against) and `git identity` (see the Git identity note above).
- **Agent guard, plugin switch, scratch folder:** the same as on macOS/Linux (SETUP.md, "What the repo's settings change in Claude Code"). In Git Bash `~` is `C:\Users\<you>`, so the scratch folder is `C:\Users\<you>\.simplex-work`.

## Verify the installation

For overall health, `simplex doctor` is the one-shot check — 19 read-only
subsystem checks (databases, transcript ingest discovery and freshness, the installed Claude Code version against the last one checked, hooks, venv drift, git identity, branch mapping, the weekly
subconscious-audit and memory-sweep state, master free of the develop-only `testing/` tree) with a
one-line fix per failure, exit 1 when
degraded. `simplex` lives in the repo venv: `source venv/Scripts/activate` in Git Bash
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
   py src/utils/agent_skills/conversation/conversation_ingest.py --dry-run
   ```
3. Confirm it reports at least 1 file processed and 1 session. Zero everything
   means discovery found no matching transcript folder: check that
   `~/.claude/projects/` exists and contains a folder with `.jsonl` files whose
   `cwd` matches this repo's path, then open a ticket.

After updating a checkout from before 2026-10-13, run `py src/utils/agent_skills/conversation/conversation_ingest.py --force` once (or `simplex history ingest --force` with the venv active): the stored token figures of transcripts still on disk become exact, and `simplex cost` stops refusing. It re-reads every transcript on disk, so sessions removed with `simplex history purge` come back unless their JSONL files were deleted.

### Statusline (optional)

In Git Bash: `cp scripts/statusline.sh ~/.claude/statusline.sh`, then add `"statusLine": {"type": "command", "command": "bash ~/.claude/statusline.sh"}` to your user-level `~/.claude/settings.json`. The script uses `py` and keeps its state and cache files in `%LOCALAPPDATA%\Temp`. After pulling a change to it, copy it again.

## Known Windows limitations

- Scheduled tasks run only while the user is logged on (per-user tasks, interactive
  token). Missed runs fire at next opportunity (`StartWhenAvailable`).
- The statusline token tracker (`track_tokens.py --claude-delta`) works only with the statusline installed (`scripts/statusline.sh`, see "Statusline" above); its state file lives in `%LOCALAPPDATA%\Temp` instead of `/tmp`.
