# Bench keeps the scribe's Bash

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-09-27_bench-git-bash-and-unity-project-path-manual-tests_reviewed.md`.
Tickets SIMP-D2-137 and SIMP-D2-126 close only on your marks.

**Verified against:** 5651385. Every free command below was run as pasted before handing over; A3 was not (it spends money).
Re-issued 2026-09-27 without its old section B (SIMP-D2-138, animal-town): that fix waits on branch `fix/SIMP-D2-138-unity-project-path` until develop is merged into animal-town (your call, 2026-09-27).
**Covers:** src/utils/agent_skills/agent_bench.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed:
- **SIMP-D2-137:** from your own terminal, `simplex bench` ran the scribe without its Bash tool
  (round of 2026-09-27, B1: `ERROR agent not honoured`). Git lives on your F: drive, and the
  test session can't read the setting that points at it. The bench now finds Git Bash itself and
  hands it over, and refuses to spend money if it can't find one.
- **SIMP-D2-126** (the bench itself) closes on A3: the step that failed last round.

Run everything in **your own Git Bash window, not inside a Claude session** — the bug only
showed outside Claude. Every A step also removes the variable with `env -u`, so the result
does not depend on how your terminal was opened.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
- [ x] `git branch --show-current` prints `develop`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `5651385` or later.

---

## A. The bench keeps the scribe's Bash tool (on `develop`)

- [x ] **A1. With the variable removed, the bench still finds Git Bash and hands it to the test session.**
      ```
      env -u CLAUDE_CODE_GIT_BASH_PATH python -c "import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_bench as a; print('child gets:', a.child_env().get('CLAUDE_CODE_GIT_BASH_PATH'))"
      ```
      Pass: `child gets: F:\Program Files\Git\bin\bash.exe`. <!-- src: agent_bench.py git_bash_path / child_env -->
      Fail: `child gets: None` — that is the old behaviour, the cause of last round's B1 error.

- [ x] **A2. The bench tests pass, including the two new ones.**
      ```
      python -m pytest tests/test_agent_bench.py
      ```
      Pass: the last line starts with `38 passed in`.
      Fail: any `failed`, or `36 passed` (the new tests are missing — wrong branch or not pulled).

- [ x] **A3. One real scribe run from this terminal keeps Bash (SPENDS about $0.30, capped at $1).**
      This is last round's B1 again, the step that failed. It takes 10–90 s.
      ```
      env -u CLAUDE_CODE_GIT_BASH_PATH simplex bench --config claude-opus-5-5:low --tasks T1 --reps 1 --budget-usd 1 --total-budget-usd 1 | grep -E '^leak guard|score|^report:'
      ```
      Pass: three lines — `leak guard watching 6 real DBs` (the number may differ, above 0), a
      `score … $… …s` line with **no `ERROR` on it**, then `report: …report.md  total spend $…`. <!-- src: agent_bench.py main per-run print; run_one "agent not honoured" check -->
      Fail: `ERROR agent not honoured: loaded tools [...]` on the score line (Bash still missing),
      or `ERROR scribe.md declares Bash but no Git Bash was found …` (the bench refused before
      spending — paste it; it means it could not find git on PATH).
      **Expected — do not report:** a score under 100%. The bench measures the model, so a failed
      check is a finding about the model; only the `ERROR` suffix matters here.
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (develop)
      $ env -u CLAUDE_CODE_GIT_BASH_PATH simplex bench --config claude-opus-5-5:low --tasks T1 --reps 1 --budget-usd 1 --total-budget-usd 1 | grep -E '^leak guard|score|^report:'
      leak guard watching 6 real DBs
      score 100%  $0.316  18.9s
      | config | runs | mean score | silent failures | errors | mean cost $ | mean time s | mean turns | mean tokens in | mean tokens out |
      report: C:\Users\<user>\AppData\Local\Temp\simplex-bench\20260928T031517Z\report.md  total spend $0.32
      (venv)

---

## Known limits

- A3 proves the fix on this machine (Git on F:). A machine with Git at the default
  `C:\Program Files\Git` never had the bug; one with no git on PATH gets the refusal instead,
  which only the automated test covers.
- SIMP-D2-138 (the Unity advice text) is not covered: its fix is parked until the develop → animal-town merge.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv `python` on PATH for this window |
| `env -u CLAUDE_CODE_GIT_BASH_PATH …` | Runs one command with that variable removed (reproduces a plain terminal) |
| `python -m pytest tests/…` | The named test files; no spend |
| `simplex bench --config … --tasks T1 --reps 1 …` | **Spends money**: one `claude -p` scribe run (~$0.30, capped at $1) |

Nothing here writes to your ticket or memory databases. A3 writes a report under your temp folder.
