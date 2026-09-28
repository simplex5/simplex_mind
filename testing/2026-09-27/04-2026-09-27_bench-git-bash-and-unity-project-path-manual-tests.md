# Bench keeps the scribe's Bash; Unity advice names the project

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-09-27_bench-git-bash-and-unity-project-path-manual-tests_reviewed.md`.
Tickets SIMP-D2-137, SIMP-D2-138 and SIMP-D2-126 close only on your marks.

**Verified against:** section A — `develop` at 5651385; section B — `animal-town` at 21285d1.
Every free command below was run as pasted before handing over; A3 was not (it spends money).
**Covers:** src/utils/agent_skills/agent_bench.py (develop), src/utils/agent_skills/unity_compile_check.py (animal-town)
**Branch under test:** section A on `develop`, section B on `animal-town` — each check is only
valid on the branch that carries its code. The steps switch branches for you and switch back.

What changed:
- **SIMP-D2-137:** from your own terminal, `simplex bench` ran the scribe without its Bash tool
  (round of 2026-09-27, B1: `ERROR agent not honoured`). Git lives on your F: drive, and the
  test session can't read the setting that points at it. The bench now finds Git Bash itself and
  hands it over, and refuses to spend money if it can't find one.
- **SIMP-D2-138:** the Unity compile hook's advice said `unity command recompile`, which fails
  when your main editor and the digger editor are both open. The advice now includes
  `--project-path "H:/projects/PROJECT_ANIMAL_TOWN"`.
- **SIMP-D2-126** (the bench itself) closes on A3: the step that failed last round.

Run everything in **your own Git Bash window, not inside a Claude session** — the bug only
showed outside Claude. Every A step also removes the variable with `env -u`, so the result
does not depend on how your terminal was opened.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `5651385` or later.

---

## A. The bench keeps the scribe's Bash tool (on `develop`)

- [ ] **A1. With the variable removed, the bench still finds Git Bash and hands it to the test session.**
      ```
      env -u CLAUDE_CODE_GIT_BASH_PATH python -c "import sys; sys.path.insert(0,'src/utils/agent_skills'); import agent_bench as a; print('child gets:', a.child_env().get('CLAUDE_CODE_GIT_BASH_PATH'))"
      ```
      Pass: `child gets: F:\Program Files\Git\bin\bash.exe`. <!-- src: agent_bench.py git_bash_path / child_env -->
      Fail: `child gets: None` — that is the old behaviour, the cause of last round's B1 error.

- [ ] **A2. The bench tests pass, including the two new ones.**
      ```
      python -m pytest tests/test_agent_bench.py
      ```
      Pass: the last line starts with `38 passed in`.
      Fail: any `failed`, or `36 passed` (the new tests are missing — wrong branch or not pulled).

- [ ] **A3. One real scribe run from this terminal keeps Bash (SPENDS about $0.30, capped at $1).**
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

## B. The Unity advice names the project (on `animal-town`)

- [ ] **B0. Switch to animal-town** (switching branches also switches which code runs):
      ```
      git checkout animal-town && git branch --show-current
      ```
      Pass: the last line is `animal-town`.
      Fail: `error: Your local changes … would be overwritten` — commit or stash them first.

- [ ] **B1. The stale-verdict advice now carries `--project-path`.**
      ```
      python -c "import sys; sys.path.insert(0,'src/utils/agent_skills'); import unity_compile_check as u; from pathlib import Path; print(u.decide({'outcome':'stale','elapsed':31.0,'errors':[],'src_mtime':1000.0,'dll_mtime':900.0}, False, 1, Path('H:/projects/PROJECT_ANIMAL_TOWN'))['systemMessage'])"
      ```
      Pass: one line ending in `NOT verified — run `unity command recompile --project-path "H:/projects/PROJECT_ANIMAL_TOWN"`, poll `recompile_status`, and confirm the DLL mtime is newer]`. <!-- src: unity_compile_check.py decide (pp) -->
      Fail: `TypeError: decide() got an unexpected keyword argument 'project'` (old code — B0 did not switch), or the line has no `--project-path`.
      **Expected — do not report:** the times in the line (e.g. `19:15:00`) are fake inputs from this command, not your editor.

- [ ] **B2. The advised command works with both editors open.** Open (or keep open) both the
      `PROJECT_ANIMAL_TOWN` and `PROJECT_ANIMAL_TOWN_digger` editors, then:
      ```
      unity command recompile_status --project-path "H:/projects/PROJECT_ANIMAL_TOWN"
      ```
      Pass: a two-line table whose second line starts `recompile_status	true	{"status":`. <!-- src: observed 2026-09-27 with both editors open -->
      Fail: `Code: AMBIGUOUS_EDITOR` (the flag was not honoured) or `No Unity Editor instances found` (the main editor is not open).
      This step does not prove the change; it proves the advice the hook now gives actually works.

- [ ] **B3. The hook's tests pass, including the new one.**
      ```
      python -m pytest tests/test_unity_compile_check.py
      ```
      Pass: the last line starts with `22 passed in`.
      Fail: any `failed`, or `21 passed`.

- [ ] **B4. Back to develop.**
      ```
      git checkout develop && git branch --show-current
      ```
      Pass: `develop`.

---

## Known limits

- A3 proves the fix on this machine (Git on F:). A machine with Git at the default
  `C:\Program Files\Git` never had the bug; one with no git on PATH gets the refusal instead,
  which only the automated test covers.
- The Unity hook's live stale verdict (a real stale DLL) is not re-created here; last round's
  SIMP-D2-118 checklist did that, and only the advice text changed.
- SIMP-D2-138 lives on `animal-town` only (Unity code never goes to develop, your 2026-09-07 decision).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv `python` on PATH for this window |
| `env -u CLAUDE_CODE_GIT_BASH_PATH …` | Runs one command with that variable removed (reproduces a plain terminal) |
| `python -m pytest tests/…` | The named test files; no spend |
| `simplex bench --config … --tasks T1 --reps 1 …` | **Spends money**: one `claude -p` scribe run (~$0.30, capped at $1) |
| `unity command recompile_status --project-path "…"` | Asks that project's open editor for its compile status; read-only |
| `git checkout animal-town` / `git checkout develop` | Branch switch |

Nothing here writes to your ticket or memory databases. A3 writes a report under your temp folder.
