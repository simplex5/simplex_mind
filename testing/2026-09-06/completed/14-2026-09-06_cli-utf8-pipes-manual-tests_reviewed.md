# CLI UTF-8 in pipes — manual tests (SIMP-D2-104)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `14-2026-09-06_cli-utf8-pipes-manual-tests_reviewed.md`. Ticket SIMP-D2-104 closes only on your marks.

**Verified against:** b6b386d989ca06c1fee04184ff0f84da1cf68467
**Covers:** src/simplex_cli/cli.py
**Branch under test:** feature/SIMP-D2-102-memory-sweep (or develop after the merge) — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this round proves: the three commands that printed `Binary file (standard input) matches`
or a `▒` block in round 13 now print readable text through a pipe in your ordinary Git Bash,
with nothing set in the environment. Every step is read-only.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`. **Run this
      round in a plain Git Bash window, not inside Claude** — Claude's shell sets
      `PYTHONUTF8=1`, which would hide the bug the fix is for.
- [x] `git branch --show-current` prints `feature/SIMP-D2-102-memory-sweep` (or `develop`).
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `b6b386d` or later.
- [ x] The shell is the one that showed the bug (nothing forces UTF-8):
      ```
      echo "PYTHONUTF8=[$PYTHONUTF8] PYTHONIOENCODING=[$PYTHONIOENCODING]"
      ```
      Pass: `PYTHONUTF8=[] PYTHONIOENCODING=[]` — both empty.
      Expected — do not report: if either is set, run `unset PYTHONUTF8 PYTHONIOENCODING`
      for this window; the fix must hold without them.

---

## A. The round-13 failures, re-run

- [x ] **A1. Doctor through grep is text again (round 13 A3).**
      ```
      simplex doctor | grep -E "checks"
      ```
      Pass: `simplex_mind doctor — 16 checks` with a real em dash.
      <!-- src: doctor.py main header line; cli.py _force_utf8 -->
      Fail: `Binary file (standard input) matches`.
evidence:
$ simplex doctor | grep -E "checks"
simplex_mind doctor — 16 checks
(venv)

- [x ] **A2. Digest through grep is text again (round 13 B3).**
      ```
      simplex digest | grep -A2 "## Memory Sweep"
      ```
      Pass: three readable lines — `## Memory Sweep`, `Memory sweep last run: 2026-09-<dd> — scanned …`,
      and either `PENDING RETIRE CANDIDATES: <n> — …` or nothing (the queue may be empty by now).
      <!-- src: session_digest.py _get_sweep_status -->
      Fail: `Binary file (standard input) matches`.
evidence:
$ simplex digest | grep -A2 "## Memory Sweep"
## Memory Sweep
Memory sweep last run: 2026-09-07 — scanned 291 active entries: 0 queued for review, 20 already pending
PENDING RETIRE CANDIDATES: 1 — propose them to the user by rule (simplex memory sweep --review, then --approve/--reject <id|all>); nothing is retired until approved, simplex memory restore reverses it
(venv)

- [x ] **A3. The dry-run tail shows a dash, not a block (round 13 B1).**
      ```
      simplex memory sweep --dry-run | tail -1
      ```
      Pass: `DRY RUN — nothing written.` — the character between `RUN` and `nothing` is `—`, not `▒`.
      <!-- src: memory_sweep.py run() -->
      Expected — do not report: the lines above it may list new `QUEUE #…` candidates; a dry
      run writes nothing.
evidence:
$ simplex memory sweep --dry-run | tail -1
DRY RUN — nothing written.
(venv)

- [x ] **A4. The bytes on the pipe are UTF-8.**
      ```
      simplex doctor | head -1 | od -An -c | head -2
      ```
      Pass: the em dash appears as the three octal bytes `342 200 224` between `doctor` and `16`.
      <!-- src: cli.py _force_utf8 — reconfigure(encoding="utf-8") -->
      Fail: a single `227` byte in that position (cp1252 — the round-13 state).
evidence:
$ simplex doctor | head -1 | od -An -c | head -2
   s   i   m   p   l   e   x   _   m   i   n   d       d   o   c
   t   o   r     342 200 224       1   6       c   h   e   c   k
(venv)

- [x ] **A5. The dispatcher tests pass.**
      ```
      venv/Scripts/python -m pytest tests/test_cli.py
      ```
      Pass: one line of dots ending in `[100%]` with no `F` in it, and no `FAILED` line
      (pyproject already passes `-q`, so no `N passed` summary is printed — that is expected).
      <!-- src: pyproject.toml addopts; tests/test_cli.py test_force_utf8_* -->

---
evidence:
$ venv/Scripts/python -m pytest tests/test_cli.py
...........                                                                                                                                                                                                                                [100%]
11 passed in 0.62s
(venv)

## Known limits

- Only the installed `simplex` command is fixed. Script-path invocations
  (`py src/utils/agent_skills/.../tool.py | grep …`) in a shell without `PYTHONUTF8` still
  encode cp1252; hooks are covered by the `PYTHONUTF8=1` in `.claude/settings.json`.
- Not covered: PowerShell pipes (a different console encoding model) — report separately if
  a PowerShell pipe shows a block character.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex doctor` / `simplex digest` | Read-only health page / session digest |
| `simplex memory sweep --dry-run` | Prints the retire proposal, writes nothing |
| `od -An -c` | Dumps the bytes of the pipe so the encoding is visible |
| `venv/Scripts/python -m pytest tests/test_cli.py` | Hermetic dispatcher tests; touches nothing real |

Nothing here writes anything or spends model tokens.
