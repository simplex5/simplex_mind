# CI bare-checkout isolation — manual tests (SIMP-D2-113)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `20-2026-09-06_ci-bare-checkout-isolation-manual-tests_reviewed.md`. Ticket SIMP-D2-113 closes only on your marks.

**Verified against:** 65aa7069091042fd6b214b9fb29b711f2d5c9061 — re-stamped 2026-09-27 (SIMP-D2-134) from c519b4b after re-running A1-A3 and B1-B2 as pasted; only the test counts changed.
**Covers:** tests/conftest.py, tests/test_checklist_audit.py, tests/test_review_workflow.py, src/utils/agent_skills/memory/memory_recall.py, .github/workflows/ci.yml
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What broke: CI run 34076369659 (develop at c29343f) failed on every matrix job at the step
"doctor classifies a bare checkout as a fresh clone". Two digest tests stubbed `list_entries`
but not `get_recent` (the Recent Decisions section switched to `get_recent` in SIMP-D2-093), so
the suite created a real, empty `database/memory/memory.db` on the bare CI checkout and doctor
then reported "config.json missing but databases exist" instead of "fresh clone detected".
The fix: every test now runs against temp memory.db / hooks.db paths, a session-level guard
fails the run if any new `*.db` appears under `database/`, and `simplex memory explain --help`
answers before touching the DB (it used to explain the literal prompt `--help`).

Section A runs in this checkout, section B in a throwaway clone under `/tmp`, section C
against GitHub. Every step runs in Git Bash, none inside a Claude session.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ x] `git branch --show-current` prints `develop`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `65aa706` or later.

---

## A. The fix on this checkout

- [x ] **A1. `simplex memory explain --help` prints usage and exits 0 instead of running an explain.**
      ```
      simplex memory explain --help | head -1; echo "rc=${PIPESTATUS[0]}"
      ```
      Pass: `usage: memory_recall.py --explain "<prompt>"   (simplex memory explain "<prompt>")` then `rc=0`. <!-- src: memory_recall.py USAGE, main() --help branch -->
      Fail: a `signal tokens:` line or an `ADMITTED`/`REJECTED` table (the old behaviour explained the prompt `--help`), or a traceback. Paste the two lines under this box.

- [ x] **A2. The full suite is green with the isolation in place.**
      ```
      pytest 2>&1 | tail -1
      ```
      Pass: `471 passed in ` followed by a time. <!-- src: pyproject.toml addopts -q; 471 collected on develop at 65aa706 -->
      Fail: any `failed` or `error` count. Do not add `-q` (pyproject already carries it; a second one hides this line).

- [x ] **A3. The session guard fires when a test creates a database under `database/`.**
      This step plants a throwaway test that opens `database/zz_probe.db`, runs it, then deletes
      both the test and the file it made — all in one command.
      ```
      cat > tests/test_zz_probe.py <<'EOF'
      import sqlite3
      from pathlib import Path


      def test_probe():
          sqlite3.connect(Path(__file__).resolve().parents[1] / "database" / "zz_probe.db").close()
      EOF
      pytest tests/test_zz_probe.py 2>&1 | grep -E "created live database files|passed"; rm -f tests/test_zz_probe.py database/zz_probe.db; ls tests/test_zz_probe.py database/zz_probe.db 2>&1 | grep -c "No such file"
      ```
      Pass: three lines — an `E       AssertionError: tests created live database files: ['database\\zz_probe.db']` line, then `1 passed, 1 error in ` (the probe test itself passes; the guard raises at session teardown), then `2` (both files are gone again). <!-- src: tests/conftest.py _no_new_live_dbs (session-scoped autouse, asserts on teardown) -->
      Fail: `1 passed in ` with no `created live database files` line — the guard did not fire. A final `0` or `1` instead of `2` means the cleanup did not run: delete `tests/test_zz_probe.py` and `database/zz_probe.db` by hand before continuing.
      Expected — do not report: the `1 error` is the guard working; the run is supposed to end red.

---

## B. The CI condition reproduced: a bare clone

- [x ] **B1. On a checkout with no local databases the suite leaves none behind.**
      The venv interpreter is called by absolute path because inside the clone a plain `python`
      can resolve to the system interpreter, which has no pytest.
      ```
      rm -rf /tmp/simplex_bare && git clone -q --branch develop /h/projects/simplex_mind /tmp/simplex_bare && cd /tmp/simplex_bare && /h/projects/simplex_mind/venv/Scripts/python.exe -m pytest -p no:cacheprovider 2>&1 | tail -1; echo "db_files=$(find database -name '*.db' | wc -l)"
      ```
      Pass: `471 passed, 1 warning in ` then `db_files=0`. <!-- src: tests/conftest.py _isolate_live_dbs redirects memory_db.DB_PATH + hook_state.DB_PATH to tmp_path -->
      Fail: `db_files=1` or more (the leak is back — `find database -name '*.db'` names the file), or a `failed`/`error` count.
      Expected — do not report: the `1 warning` is a pre-existing `DeprecationWarning: invalid escape sequence '\('` from `checklist_new.py` line 48 that only shows when the file is compiled fresh (a dev checkout has a cached `.pyc` and prints no warning). Tracked separately as SIMP-D2-114.
      You are now inside `/tmp/simplex_bare` — B2 runs there.

- [x ] **B2. Doctor on that bare clone now classifies it as a fresh clone (the CI assertion), then the clone is removed.**
      ```
      /h/projects/simplex_mind/venv/Scripts/python.exe src/utils/agent_skills/doctor.py | grep -E "onboarding|^RESULT"; echo "rc=${PIPESTATUS[0]}"; cd /h/projects/simplex_mind && rm -rf /tmp/simplex_bare && echo cleaned
      ```
      Pass: first line `[FAIL] onboarding: fresh clone detected — no config.json and no local state`, then `       -> follow the onboarding flow in SETUP.md`, then a `RESULT: DEGRADED — ` line, then `rc=1`, then `cleaned`. <!-- src: doctor.py check_onboarding fresh_clone branch; .github/workflows/ci.yml step "doctor classifies a bare checkout as a fresh clone" greps "fresh clone" and requires rc != 0 -->
      Fail: `[FAIL] onboarding: config.json missing but databases exist (untracking migration)` — that is the exact line CI saw before the fix.
      Expected — do not report: `RESULT: DEGRADED` and `rc=1` are correct here; a bare clone has no config, projects.yaml or databases, and the CI step requires the non-zero exit. The failed/warning counts after `RESULT: DEGRADED —` can differ from CI's; only the onboarding line matters.

---

## C. GitHub CI on the pushed commit

- [ x] **C1. Push develop (spend: one push to origin; no project branch is touched).**
      ```
      git push origin develop 2>&1 | tail -1
      ```
      Pass: a line ending in `develop -> develop`. <!-- src: push_guard.py allows master/develop -->
      Fail: `Everything up-to-date` means develop was already pushed — fine, continue to C2. Any `[rejected]` line: stop and report.

- [x ] **C2. The CI run for YOUR head commit concludes success (waits up to ~4 minutes for the run to finish).**
      The first line pins the run to your commit so a stale run cannot pass this step.
      ```
      sha=$(git rev-parse HEAD); sleep 20; run=$(gh run list --branch develop --limit 1 --json databaseId -q '.[0].databaseId'); gh run watch "$run" --exit-status >/dev/null; echo "rc=$?"; gh run view "$run" --json headSha,conclusion -q '"\(.headSha[0:7]) \(.conclusion)"'; echo "head=${sha:0:7}"
      ```
      Pass: `rc=0`, then a line `<7 hex> success`, then `head=<the same 7 hex>`. <!-- src: .github/workflows/ci.yml jobs test (ubuntu/windows × 3.10/3.12): ruff, pytest, doctor step -->
      Fail: `rc=1` with `<sha> failure` — open `gh run view "$run"` and paste the failing step name. If the two 7-hex values differ, the listed run is not yours: wait a minute and rerun the command.
      Write the run id here for the record: ____

---

## Known limits

- The suite's hooks.db leak in `test_memory_write.py` / `test_review_workflow.py` (the duplicate guard logging to the live hooks.db) is closed by the same isolation fixture but has no dedicated step; B1's `db_files=0` covers it indirectly.
- CI's doctor step is exercised on GitHub's runners only in C2; B2 mirrors it locally with the same script, not the installed `simplex` entry point (which would resolve to this repo, not the clone).
- The `DeprecationWarning` from `checklist_new.py` is observed, not fixed (SIMP-D2-114).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex`, `pytest` and the venv `python` on PATH for this terminal window |
| `simplex memory explain --help` | Prints the recall tool's usage; read-only |
| `pytest` | Full suite (~30 s); writes only under pytest's temp dirs |
| `pytest tests/test_zz_probe.py` | Runs the planted probe test (A3); the step deletes the probe and its db file afterwards |
| `git clone -q --branch develop /h/projects/simplex_mind /tmp/simplex_bare` | Throwaway clone of your local repo under the Windows temp dir; removed in B2 |
| `/h/projects/simplex_mind/venv/Scripts/python.exe -m pytest -p no:cacheprovider` | Suite inside the clone without writing a `.pytest_cache` there |
| `/h/projects/simplex_mind/venv/Scripts/python.exe src/utils/agent_skills/doctor.py` | Doctor against the clone's own tree; read-only, exit 1 when degraded |
| `git push origin develop` | Spend: one push to GitHub; triggers CI |
| `gh run list` / `gh run watch --exit-status` / `gh run view` | GitHub CLI reads of the CI run; `watch` blocks until the run finishes |

Nothing here writes anything unless a step says so.
