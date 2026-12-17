> Confirmed by the user on 2026-12-17 ("1: a 2:a 3:a"): A1-B2 passed in the automated pass (runner marks recorded); C1 passed live in a fresh Antigravity CLI session on 2026-12-17 (SessionStart injected Session Digest, PreInvocation injected reading-step reminder).

# Antigravity hooks — manual tests (SIMP-D2-276)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-12-17_antigravity-hooks-manual-tests_reviewed.md`. Ticket SIMP-D2-276 closes only on your marks.

**Verified against:** 1eeef86afea2e357816158b8fcfb91ecac14b938
**Covers:** .agents/hooks.json, src/utils/agent_skills/antigravity_hooks.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/file_sweep.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside an Antigravity or Claude session the venv is not
      active: use `venv/Scripts/simplex.exe ...` (`! venv/Scripts/simplex.exe ...` in Claude Code).
- [x] `git branch --show-current` prints `develop`.
- [x] `git pull` prints `Already up to date.` or fast-forwards to `1eeef86` or later.

---

## A. Registration, doctor, and unit tests

- [x] **A1. Doctor confirms all 5 Antigravity lifecycle hooks are registered.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex doctor | grep -F "agy hooks"
      ```
      Pass: `[ OK ] agy hooks: SessionStart, PreInvocation, PreToolUse, PostToolUse, Stop registered via antigravity_hooks.py` <!-- src: src/utils/agent_skills/doctor.py check_agy_hooks -->.
      Fail: line is missing, shows `[WARN]` or `[FAIL]`, or omits any of the 5 events. Paste the line under this box.

- [x] **A2. Focused Antigravity hooks, doctor, and file-sweep unit tests pass.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      pytest tests/test_antigravity_hooks.py tests/test_doctor.py tests/test_file_sweep.py
      ```
      Pass: summary line ends with `230 passed in` and exit status `0` <!-- src: tests/test_antigravity_hooks.py -->.
      Fail: any failure or error line. Paste the summary under this box.

- [x] **A3. File sweep treats `.agents/hooks.json` as a code root reaching `antigravity_hooks.py`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -c "from pathlib import Path; import sys; sys.path.insert(0, 'src/utils/agent_skills'); import file_sweep; print(file_sweep.unreached_among(Path('.'), ['.agents/hooks.json', 'src/utils/agent_skills/antigravity_hooks.py', 'tests/test_antigravity_hooks.py']))"
      ```
      Pass: prints `[]` <!-- src: src/utils/agent_skills/file_sweep.py unreached_among -->.
      Fail: prints a non-empty list naming any of the 3 files. Paste the output under this box.

---

## B. Adapter translation, guard blocking, and fail-open checks

- [x] **B1. `PreToolUse` denies pushing a feature branch through the real `.agents/hooks.json` Windows command.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -c "import json, subprocess; cfg = json.load(open('.agents/hooks.json', encoding='utf-8')); cmd = cfg['simplex-mind']['PreToolUse'][0]['hooks'][0]['command']; payload = json.dumps({'conversationId': 'chk-b1', 'cwd': 'H:/projects/simplex_mind', 'toolCall': {'id': 't1', 'name': 'run_command', 'args': {'CommandLine': 'git push origin feature/SIMP-D2-999-test'}}}); p = subprocess.run('cmd /c ' + cmd, input=payload, text=True, capture_output=True, cwd='.agents'); print('exit=' + str(p.returncode)); print(p.stdout.strip())"
      ```
      Pass: prints `exit=0` and a single JSON object containing `"decision": "deny"` and `"Push guard (SIMP-D2-053): ref-not-allowed ('feature/SIMP-D2-999-test')"` <!-- src: src/utils/agent_skills/antigravity_hooks.py _handle_pre_tool_use -->.
      Fail: `exit` is non-zero, `"decision"` is `"allow"`, or output is not valid JSON. Paste the output under this box.

- [x] **B2. `PreInvocation` debounces `invocationNum > 0` to `{}` and malformed stdin fails open cleanly.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -c "import subprocess, sys; p1 = subprocess.run([sys.executable, 'src/utils/agent_skills/antigravity_hooks.py', 'PreInvocation'], input='{\"conversationId\":\"chk-b2\",\"invocationNum\":1,\"lastUserInput\":\"hi\"}', text=True, capture_output=True); p2 = subprocess.run([sys.executable, 'src/utils/agent_skills/antigravity_hooks.py', 'PreToolUse'], input='not-valid-json', text=True, capture_output=True); print('debounce:', p1.returncode, p1.stdout.strip()); print('failopen:', p2.returncode, p2.stdout.strip())"
      ```
      Pass: prints `debounce: 0 {}` and `failopen: 0 {"decision": "allow"}` <!-- src: src/utils/agent_skills/antigravity_hooks.py _handle_pre_invocation default_output -->.
      Fail: either return code is non-zero or stdout differs from `{}` / `{"decision": "allow"}`. Paste the output under this box.

---

## C. Live Antigravity CLI session check (in your own Antigravity terminal)

- [x] **C1. Open a fresh Antigravity CLI session in `H:/projects/simplex_mind` and verify startup hooks fire automatically.**
      ```
      cd /h/projects/simplex_mind
      agy
      ```
      (Inside the new Antigravity prompt, ask: `Did SessionStart inject a Session Digest and did PreInvocation inject a reading-step reminder? Do not run any tools.`)
      Pass: Antigravity answers yes to both — it sees the Session Digest (with the active project and latest tickets) without running `simplex digest`, and it received `<reading-step>` on the prompt <!-- src: src/utils/agent_skills/antigravity_hooks.py _handle_session_start _handle_pre_invocation -->.
      Fail: Antigravity says no Session Digest or no `<reading-step>` was injected, or errors on hook startup. Paste what it said under this box.
      Expected — do not report: an already-open Antigravity session started before this commit will not have `SessionStart` stamped until you open a fresh session.

      Observed live (2026-12-17): SessionStart injected Session Digest (develop, freecad-workflow, latest tickets, ref file) and PreInvocation injected `<reading-step>` automatically without running `simplex digest`.

---

## Known limits

- Accepted limit (SIMP-D2-276 F1): `src/utils/agent_skills/tickets/pretooluse_gate.py:287-305` (`careful_list()`) reads only `.claude/settings.json`, so Claude Code edits to `.agents/hooks.json` or `src/utils/agent_skills/antigravity_hooks.py` do not emit the Careful-mode hook warning (all 14 existing hook scripts were frozen in this ticket; zero impact on Antigravity hook execution).
- Accepted limit (SIMP-D2-276 F2): sum of sequential per-child timeouts in `antigravity_hooks.py` can meet or exceed `.agents/hooks.json` outer timeouts (`PreInvocation` 32s vs 30s, `PreToolUse` Bash 75s vs 30s, `Stop` 60s vs 60s) if a child script hangs to its full timeout; normal runs finish in under 50 ms and Antigravity fails open on outer timeout.
- Not tested on macOS/Linux: the Unix `sh -c` fallback arm (`../venv/bin/python`) of `.agents/hooks.json` was syntax-tested under Git Bash `sh -c` on Windows, not on a native macOS or Linux checkout.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and `pytest` on PATH for this Git Bash window |
| `simplex doctor` | Runs all 54 brain health checks including `agy hooks` (read-only) |
| `pytest tests/test_antigravity_hooks.py tests/test_doctor.py tests/test_file_sweep.py` | Runs the 230 focused unit tests for hooks, doctor, and file sweep |
| `agy` | Launches an interactive Antigravity CLI session (uses normal Antigravity model quota) |

Nothing here writes anything unless a step says so.
