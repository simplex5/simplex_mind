# Access log FK repair: manual tests (SIMP-D1-064)

> **REVIEW ROUND 2026-10-03: WAIVED BY THE USER. This copy was written by the agent, not the user.**
>
> The user did not run this checklist. Their words, verbatim: "as for the checklist just say its
> a pass. i don't want to check it." Every box below is left unticked on purpose: no step was
> tested by the user.
>
> Agent-run evidence, D1 (Linux), develop at 3da7965, 2026-10-03, on a scratch copy of the
> pre-fix backup (the live memory.db was not touched):
>
> ```
> A1  copied
> A2  before: user_version 4 | fk violations 73
> A3  after: user_version 5 | fk violations 0 | access-log rows 73
> A4  backup access-log rows 73
> A5  cleaned
> B1  2 passed, 31 deselected in 0.50s
> C1  [ OK ] db integrity: 4 database(s): FKs + integrity clean
> ```

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-13_access-log-fk-repair-manual-tests_reviewed.md`. Ticket SIMP-D1-064 closes only on your marks.

**Verified against:** aa0208bff407f088f131e8d38c65287dde4f5ce3. Every fenced command was dry-run as pasted on 2026-09-13 (D1, Linux bash, venv active): A2 `4` then `73`, A3 `user_version 5 | fk violations 0 | access-log rows 73`, A4 `73`, B1 `2 passed`, C1 `[ OK ] db integrity`.
**Covers:** src/utils/agent_skills/memory/memory_db.py, tests/test_memory_db.py, src/utils/agent_skills/doctor.py
**Branch under test:** develop (or comfyui once develop is merged into it). This check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/<user>/projects/<user>_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/<user>/projects/<user>_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: prefix commands with `! venv/bin/python ...` instead of `! python ...`.
- [ ] `git branch --show-current` prints `develop` (or `comfyui` after the merge).
- [ ] `git log --oneline -20 | grep -c SIMP-D1-064` prints `1` or more (the fix commit `aa0208b` is on this checkout).

---

## A. The repair on a real broken database (a copy of this machine's pre-fix backup)

This machine's live memory.db was already repaired on 2026-09-13. So the before/after is shown on a
copy of the backup taken just before the fix (`database/backups/20260913-191607Z`), in `/tmp`. Your live
memory.db is never touched by section A.

- [ ] **A1. Copy the pre-fix backup.**
      ```
      rm -f /tmp/chk064.db* && cp database/backups/20260913-191607Z/memory.db /tmp/chk064.db && echo copied
      ```
      Pass: `copied`.
      Fail: `cp: cannot stat ... No such file or directory`, which means the backup folder was deleted; stop and report.

- [ ] **A2. BEFORE: the copy is broken.**
      ```
      sqlite3 /tmp/chk064.db "PRAGMA user_version" && sqlite3 /tmp/chk064.db "PRAGMA foreign_key_check" | wc -l
      ```
      Pass: two lines, `4` then `73` (schema version 4; 73 access-log rows whose link points at the dropped `memory_entries_old`).
      Fail: second line `0`, which means the copy is not the broken pre-fix state and section A proves nothing.

- [ ] **A3. AFTER: opening it with the fixed code repairs it.**
      ```
      python -c "import sys; sys.path.insert(0,'src/utils/agent_skills'); from pathlib import Path; from memory import memory_db; memory_db.DB_PATH=Path('/tmp/chk064.db'); c=memory_db.get_connection(); print('user_version', c.execute('PRAGMA user_version').fetchone()[0], '| fk violations', len(c.execute('PRAGMA foreign_key_check').fetchall()), '| access-log rows', c.execute('SELECT count(*) FROM memory_access_log').fetchone()[0])"
      ```
      Pass: `user_version 5 | fk violations 0 | access-log rows 73`.
      <!-- src: memory/memory_db.py get_connection -> run_migrations -> _migration_5_repair_access_log_fk -->
      Fail: `fk violations 73` (the repair did not run) or a row count other than A4's number (rows were lost).

- [ ] **A4. No rows were lost: the untouched backup has the same count.**
      ```
      sqlite3 database/backups/20260913-191607Z/memory.db "SELECT count(*) FROM memory_access_log"
      ```
      Pass: `73`, the same number A3 printed as `access-log rows`.
      Fail: a different number from A3.

- [ ] **A5. Clean up.**
      ```
      rm -f /tmp/chk064.db* && echo cleaned
      ```
      Pass: `cleaned`.

## B. Regression tests

- [ ] **B1. The two new tests pass.**
      ```
      python -m pytest tests/test_memory_db.py -k access_log
      ```
      Pass: the last line starts with `2 passed`.
      <!-- src: tests/test_memory_db.py test_legacy_db_access_log_fk_survives_migrations, test_access_log_repair_is_noop_on_healthy_db -->
      Fail: `failed` anywhere in the last line.

## C. Doctor on the live databases

- [ ] **C1. Doctor's integrity check is green.**
      ```
      python src/utils/agent_skills/doctor.py | grep "db integrity"
      ```
      Pass: `[ OK ] db integrity: 4 database(s): FKs + integrity clean`.
      <!-- src: doctor.py check_db_integrity -->
      Fail: `[FAIL] db integrity: memory.db: N foreign-key violation(s)`.
      Expected, do not report: the overall RESULT line may still say `with 2 warning(s)` (memory sweep not yet run until the 2026-09-20 cron; 16 project ticket DBs awaiting v3 migration). Those are unrelated to this fix.

---

## Known limits

- The Windows desktop (D2) is not covered here. Its memory.db repairs itself the first time any memory tool opens it after pulling this commit; confirm there with step C1 in Git Bash (`python` instead of `venv/bin/python`).
- Orphaned access-log rows (a `memory_id` with no matching memory) would still be reported by doctor; none exist on D1, and this fix intentionally does not delete data.
- Migration 2 itself is unchanged (shipped migrations are frozen, SIMP-D2-040); migration 5 repairs its side effect on every DB that ran it, including very old DBs that run 2 and 5 back to back (covered by B1's first test).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts the venv's `python` on PATH for this terminal window |
| `sqlite3 FILE "PRAGMA foreign_key_check"` | Lists every row whose foreign key points nowhere (read-only) |
| `sqlite3 FILE "PRAGMA user_version"` | Prints the schema version the migrations have reached (read-only) |
| `python -c "... memory_db.get_connection() ..."` | Opens a DB with the brain's code, which runs pending migrations on that file (writes only to `/tmp/chk064.db`) |
| `python -m pytest tests/test_memory_db.py -k access_log` | Runs the two regression tests on temp databases; no spend |
| `python src/utils/agent_skills/doctor.py` | Read-only health check |

Nothing here writes anything unless a step says so; the only write is to `/tmp/chk064.db` in A3.
