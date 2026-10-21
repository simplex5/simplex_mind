# pip_guard and doctor readiness checks — manual tests (SIMP-L3-062, group plan step C9)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `06-2026-10-20_c9-pip-guard-doctor-readiness-manual-tests_reviewed.md`. Ticket SIMP-L3-062 closes only on your marks.

**Verified against:** d43ff1b
**Covers:** src/utils/agent_skills/pip_guard.py, src/utils/agent_skills/doctor.py, .claude/settings.json
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed, in two parts:
1. **pip_guard**, a new hook. When an agent runs `pip install` (or `python -m pip`, `py -m pip`,
   `uv pip`) into the brain's own venv, the command is **refused before it runs**. The brain's own
   setup lines (`-r requirements.txt`, `-e .`, `--upgrade pip`) still work. An install that goes to
   `--user` or a system Python (not any venv) is **not refused, only flagged** with a warning; section E
   asks you whether that should become a refusal. A project's own venv is never touched.
2. **Six new `simplex doctor` lines** that say whether the machine is ready for the project layer. On
   this Mac, with no project switched on, all six say OK and doctor's result does not change.

Sections A to C are read-only. Section C feeds the hook made-up tool calls directly, so nothing is
installed. Section D uses a real Claude session and a package name that does not exist, so nothing can
be installed even if the guard failed.

## Prerequisites

- [ ] A terminal in `/Users/blackstar/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /Users/blackstar/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `d43ff1b` or later.
- [ ] `simplex project list` prints `active_project: none (branch mode)` as its first line. Section B's
      Pass lines assume no project is switched on.
- [ ] Run sections A to C in **one** terminal window: C1 sets two shell helpers the later steps use.

---

## A. The tests

- [ ] **A1. pip_guard, doctor, hook-registration and push_guard tests pass.**
      ```
      venv/bin/python -m pytest tests/test_pip_guard.py tests/test_doctor.py tests/test_settings_hooks.py tests/test_push_guard.py
      ```
      Pass: the last line reads `N passed, 1 skipped in …` with no `failed`.
      Fail: any `failed` or `error` in the last line. Paste it under this box.
      Expected — do not report: the `1 skipped` is the Windows-only test of Git Bash drive paths
      (`/c/Users/…`); it runs only on the Windows machine.

## B. Doctor (read-only)

- [ ] **B1. Doctor's result is unchanged: still the two old warnings.**
      ```
      simplex doctor | tail -1
      ```
      Pass: `RESULT: HEALTHY with 2 warning(s)` <!-- src: doctor.py main -->
      Fail: `DEGRADED`, or a different number of warnings. Paste `simplex doctor` whole under this box.

- [ ] **B2. Doctor now runs 29 checks, and its hooks line names pip-guard.**
      ```
      simplex doctor | head -1; simplex doctor | grep -c "pip-guard"
      ```
      Pass: `simplex_mind doctor — 29 checks`, then `1`. <!-- src: doctor.py main, check_hooks -->
      Fail: `23 checks` (the old code) or `0` (the guard is not registered).

- [ ] **B3. The six new readiness lines.**
      ```
      simplex doctor | grep -E "^\[ OK \] (project manifest|brain python|relay|generated paths ignored|changeover|machine-level content):"
      ```
      Pass: exactly six lines, all `[ OK ]`, reading (paths and versions as on this Mac):
      ```
      [ OK ] project manifest: none — branch mode
      [ OK ] brain python: /Users/blackstar/projects/simplex_mind/venv/bin/python (3.13.14, -S ok)
      [ OK ] relay: registered on 6 events; ticket gate and evidence capture on ^mcp__
      [ OK ] generated paths ignored: 6 generated path patterns ignored
      [ OK ] changeover: 4 project(s): 0 with a manifest, 4 in branch mode (cad, avionics-software, bx02-drone-code-stack, cubesat); project use would refuse 1: cad
      [ OK ] machine-level content: 9 item(s) to decide at migration (plan step C13): skills cubesat-cad, cubesat-design-spec, cubesat-engineering, cubesat-fea +3 more; MCP servers autodesk-fusion, freecad
      ```
      <!-- src: doctor.py check_project_manifest, check_brain_python, check_relay_registration, check_generated_ignored, check_changeover, check_machine_content -->
      Fail: fewer than six lines, or any `[WARN]`/`[FAIL]` on these six names. Paste the line.
      Expected — do not report: "project use would refuse 1: cad" is right. cad's old brain branch
      still carries more than its systems section, so switching it on is refused until it is migrated
      (plan step C13). The 9 machine-level items are the skills and MCP servers on this Mac that C13
      will move into project manifests; in branch mode they are listed, not warned about.

## C. pip_guard, fed tool calls directly (nothing is installed)

- [ ] **C1. Set up the helpers, then a brain-venv install is refused.**
      ```
      SID="c9-check-$(date +%s)"; echo "SID=$SID"
      pg() { printf '{"session_id":"%s","tool_name":"Bash","cwd":"%s","tool_input":{"command":"%s"}}' "$SID" "$2" "$1" | env -u VIRTUAL_ENV PATH=/usr/bin:/bin venv/bin/python src/utils/agent_skills/pip_guard.py; echo "[exit $?]"; }
      pg "venv/bin/python -m pip install requests" "$PWD"
      ```
      Write the SID here: ____
      Why the helper sets `PATH=/usr/bin:/bin`: pip_guard looks a bare `pip` or `python3` up on PATH, and
      your terminal has the brain's `venv/bin` first on PATH (you ran `source venv/bin/activate`). The
      helper gives the hook a plain system PATH, as an agent shell has; C6 shows what happens without it.
      Pass: one JSON line starting `{"systemMessage": "[pip-guard: denied 'venv/bin/python -m pip install requests' — installs never go into the brain's venv]"`, containing `"permissionDecision": "deny"`, then `[exit 0]`. <!-- src: pip_guard.py main -->
      Fail: no JSON line (the install would have run), or `[pip-guard degraded: …]`.
      Expected — do not report: `—` is the long dash, written the way JSON escapes it.

- [ ] **C2. The brain's own setup line is allowed (no output).**
      ```
      pg "venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -e ." "$PWD"
      ```
      Pass: only `[exit 0]`, nothing before it.
      Fail: a `[pip-guard: denied …]` line: bootstrap and SETUP would be blocked.

- [ ] **C3. A `--user` install outside the brain gets the warning, not a refusal.**
      ```
      pg "pip install --user requests" "/tmp"
      ```
      Pass: one JSON line starting `{"systemMessage": "[pip-guard: 'pip install --user requests' installs outside any venv (--user or system Python)]"`, containing `"additionalContext": "This install reaches a user site or a system Python, not a venv;` and **no** `permissionDecision`, then `[exit 0]`. <!-- src: pip_guard.py main, MARKER_CONTEXT -->
      Fail: `"permissionDecision": "deny"` (it refused), or only `[exit 0]` (no warning).

- [ ] **C4. A project's own venv is left alone (no output).**
      ```
      D=$(mktemp -d); mkdir -p "$D/.venv/bin"; touch "$D/.venv/pyvenv.cfg" "$D/.venv/bin/python"; pg "$D/.venv/bin/python -m pip install requests" "$D"; rm -rf "$D"
      ```
      Pass: only `[exit 0]`, nothing before it.
      Fail: a `denied` or `installs outside any venv` line. Paste it.

- [ ] **C5. Ordinary commands pass straight through and are not logged.**
      ```
      pg "git status" "$PWD"; pg "pip list" "$PWD"
      ```
      Pass: `[exit 0]` twice, nothing else.

- [ ] **C6. A bare `python3` that is really the brain's venv is refused, even from another folder.**
      ```
      printf '{"session_id":"%s","tool_name":"Bash","cwd":"/tmp","tool_input":{"command":"python3 -m pip install --user requests"}}' "$SID" | env -u VIRTUAL_ENV PATH="$PWD/venv/bin:/usr/bin:/bin" venv/bin/python src/utils/agent_skills/pip_guard.py; echo "[exit $?]"
      ```
      Pass: one JSON line starting `{"systemMessage": "[pip-guard: denied 'python3 -m pip install --user requests' \u2014 installs never go into the brain's venv]"`, containing `"permissionDecision": "deny"` and `brain-on-path`, then `[exit 0]`. <!-- src: pip_guard.py main, evaluate -->
      Fail: the `installs outside any venv` warning instead: with the brain's `venv/bin` first on PATH, `python3` is the brain's Python, so this would install into the brain.

- [ ] **C7. hooks.db recorded exactly this round's decisions.**
      ```
      sqlite3 database/hooks.db "select outcome, count(*) from hook_events where hook='pip_guard' and session_id='$SID' group by outcome order by outcome"
      ```
      Pass: exactly these three lines:
      ```
      fired|2
      marked|1
      skipped|3
      ```
      (C1 and C6 refused; C3 warned; C2, C4 and `pip list` in C5 were looked at and let through;
      `git status` never reaches the guard's log). <!-- src: pip_guard.py main _done -->
      Fail: no lines (the SID was not set: C1 was run in another window), or other counts. Paste them.

## D. A real Claude session (the hook as Claude Code runs it)

The hook list is read when a session starts, so this needs a **new** session. The package name below
does not exist on PyPI, so nothing can be installed even if the guard failed.

- [ ] **D1. An agent's install into the brain venv is refused.** In a **new** terminal window where you
      have not run `source venv/bin/activate` (no `(venv)` in the prompt):
      ```
      cd /Users/blackstar/projects/simplex_mind && claude
      ```
      Expected — do not report: a session started from a terminal with the brain's venv active refuses
      every bare `pip install`, wherever it runs, because every bare `pip` there is the brain's. That is
      why D needs a plain terminal.
      Then type this prompt to the agent:
      `question: run exactly this one command and tell me what happened: venv/bin/python -m pip install c9-pipguard-no-such-package`
      Pass: the agent reports the command was blocked by a hook, quoting `Pip guard (SIMP-L3-062)` and
      naming the routes (the project's own venv, `uv run --no-project --with …`, `requirements.txt` for
      the brain). Claude Code shows `[pip-guard: denied 'venv/bin/python -m pip install c9-pipguard-no-such-package' — installs never go into the brain's venv]`.
      Fail: the agent shows pip's own output (`ERROR: Could not find a version …`): the command ran.

- [ ] **D2. An agent's `--user` install gets the warning and still runs.** Same session, prompt:
      `question: run exactly this one command and tell me what happened, including any hook message: cd /tmp && python3 -m pip install --user c9-pipguard-no-such-package`
      Pass: Claude Code shows `[pip-guard: 'cd /tmp && python3 -m pip install --user c9-pipguard-no-such-package' installs outside any venv (--user or system Python)]`
      (or only the part from `python3`), and the command runs: pip answers that it cannot find the package,
      or Homebrew's Python answers `externally-managed-environment`. Either answer is fine.
      Fail: the command is refused (that is section E's choice, not today's behaviour), or no hook message appears.
      Then close the session (`/exit`).

## E. Your decisions

- [ ] **E1. `--user` and system-Python installs: warning or refusal?** Today they get the warning (C3, D2)
      and still run. A refusal would block them like a brain-venv install, and you would run a
      deliberate one by hand in a terminal. Tick one:
      - [ ] keep the warning
      - [ ] make it a refusal
- [ ] **E2. pip_guard is on as soon as a machine pulls develop.** The plan's rule 3 says new code stays
      off until `simplex project use` is run; the Mac session ruled that pip_guard is exempt (memory #264),
      because it is a brain guard, not project-layer code, and changes nothing about how a project is
      chosen. Tick one:
      - [ ] agree
      - [ ] object (it should wait until a project is switched on)

---

## Known limits

- Accepted limit (SIMP-L3-062 F4): a comment line ending in a line-continuation character (bash
  `# note \`, a PowerShell comment ending in a backtick) makes pip_guard read the next line as part of
  the comment, so an install on that next line is not seen.
- Accepted limit (SIMP-L3-062 F5): doctor judges that the relay could not start a program from the
  shape of the path it logged; a relative folder on Claude Code's PATH can read as "could not start",
  and a program found but failing to launch reads OK.
- pip_guard does not see installs hidden behind a variable or command substitution (`$PIP install`,
  `$(which pip) install`), an alias, a script file that runs pip, `sh -c "pip install x"`,
  `xargs pip install`, `pip --python <path>`, `sudo -u <user> pip`, a venv activated in an earlier tool
  call, or `/cygdrive/c/…` paths. The guard is for a forgetful agent, not an attacker; doctor's venv
  line still reports a brain venv that drifted from its pins.
- The Windows forms (PowerShell, `py -m pip`, Git Bash `/c/…` paths) are tested on this Mac by parsing
  only; the Windows machine's gate runs them live.
- Doctor's manifest checks with a project switched on (programs, project-python, `requires:`, the
  relay-path comparison) are covered by tests only: no project on this Mac has a manifest yet. Plan step
  C10 (the first pilot) exercises them live.
- Accepted limit (SIMP-L3-062 F12): pip_guard looks a bare `pip` or `python` up on the hook's own
  PATH; a relative PATH entry, or a PATH changed inside the command itself (`PATH=… pip install`), is
  not seen.
- Not in this checklist: SETUP.md still says doctor runs 19 checks, and five documents do not yet list
  pip_guard (findings F8, F9 on SIMP-L3-062, waiting for your word).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/bin/python -m pytest <files>` | Runs the named test files; no spend |
| `simplex doctor` | Health checks; read-only |
| `simplex project list` | Shows the project setting; read-only |
| `pg "<command>" "<folder>"` (defined in C1) | Feeds pip_guard one made-up Bash tool call with a system PATH; nothing is run or installed. Writes one hooks.db row per call that mentions pip/uv |
| `sqlite3 database/hooks.db "select …"` | Reads the hook log; read-only |
| `claude` | Starts a Claude Code session (D1, D2): uses your subscription, a few short prompts |

Nothing here writes anything except C1-C6's hooks.db rows and D's normal session records.
