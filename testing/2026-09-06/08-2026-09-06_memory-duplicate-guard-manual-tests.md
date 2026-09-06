# Memory near-duplicate guard — manual tests (SIMP-D2-094)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `08-2026-09-06_memory-duplicate-guard-manual-tests_reviewed.md`. Ticket SIMP-D2-094 closes only on your marks.

**Verified against:** 5c16915839ea8255bd63579e65e28d0b8bd9ed68 (the working tree also carried
untracked reviewer notes — `random_docs/`, `.hermes_scratch_*.py` — which are not under test)
**Covers:** src/utils/agent_skills/memory/memory_write.py, src/utils/agent_skills/memory/memory_db.py, src/utils/agent_skills/memory/distiller.py
**Branch under test:** feature/SIMP-D2-093-memory-hygiene — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

This round proves that `simplex memory write` now checks memory.db for an existing entry that
already holds most of the new entry's words before writing: a near-verbatim twin of a visible
entry is REFUSED (nothing written) with the two exits named, a partial overlap or a twin in
another project's pool only WARNS, `--allow-duplicate` and `--supersedes` are the ways
through, and every verdict lands in hooks.db. Run the steps in order — later steps depend on
the ids minted earlier. Every entry this checklist creates starts with `checklist 094:` and is
retired in section D; retired rows stay in memory.db as inactive history (expected).

Coverage, the number the guard scores, is the share of the NEW entry's content words (stop
words removed) that one existing entry already contains — absolute, not relative to the rest
of the pool. <!-- src: memory_db.py find_similar_entries docstring -->

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `feature/SIMP-D2-093-memory-hygiene`.
- [ ] `git pull` prints `Already up to date.` or `There is no tracking information for the
      current branch.` — expected, do not report: this feature branch is local-only.
- [ ] Round 07 (SIMP-D2-093) has been run on this checkout, or at least its A1 passes
      (memory.db on schema v4) — this round uses `--supersedes` and `simplex memory retire`.

---

## A. The refusal band

- [ ] **A1. Seed the entry the guard will protect.**
      ```
      simplex memory write --db-only --scope global --type fact --importance 3 --content "checklist 094: the push guard hook denies publishing project branches from the brain repo"
      ```
      Pass: first line `OK Memory entry created with ID <N>` — write N here: ____
      <!-- src: memory_db.py _insert_entry message; _common.py cli_finish -->
      Expected — do not report: no WARN is expected here (measured on D2 on 2026-09-06: the
      closest existing entry, the SIMP-D2-053 push-guard decision, shares 55% of these
      words — under the 60% warn band); if your memory.db differs and a `WARN
      near-duplicate of #…` line prints, it does not stop the write — only the OK line is
      asserted here.
      Fail: an `ERROR …` line. Paste it.

- [ ] **A2. A near-verbatim rewrite of a visible entry is refused, nothing written.**
      ```
      simplex memory write --db-only --scope global --content "checklist 094: the push guard hook denies publishing project branches from the brain repo again"; echo "exit=$?"
      ```
      Pass: `ERROR Refused: near-duplicate of #<N> (100% of this entry's words are already in
      it, scope global): "checklist 094: the push guard hook denies publishing project
      branches from the brain repo" — if this replaces it, rerun with --supersedes <N>; if
      both should exist, rerun with --allow-duplicate.` then `exit=1`.
      (11 of the new entry's 11 content words are in #<N>; "again" is not a content word.)
      <!-- src: memory_write.py check_duplicate refusal message; DUP_REFUSE_COVERAGE = 0.85 -->
      Then confirm nothing landed:
      ```
      python -c "import sqlite3;c=sqlite3.connect('database/memory/memory.db');print(c.execute(\"select count(*) from memory_entries where content like 'checklist 094:%'\").fetchone()[0])"
      ```
      Pass: `1`.
      Fail: an `OK` line, `ERROR Unknown error`, `exit=0`, or a count of `2`. Paste it.

- [ ] **A3. A project-scoped write hitting a GLOBAL entry names the widen exit.**
      ```
      simplex memory write --db-only --scope animal-town --content "checklist 094: the push guard hook denies publishing project branches from the brain repo again"; echo "exit=$?"
      ```
      Pass: an `ERROR Refused: near-duplicate of #<N> …` line whose first exit reads
      `rerun with --supersedes <N> --scope global` (a project-scoped successor may not
      narrow a global fact — the exit widens instead), then `exit=1`.
      <!-- src: memory_write.py check_duplicate: replace = '--supersedes ID --scope global' when the hit is global -->
      Fail: `--supersedes <N>;` without `--scope global`, or an `OK` line. Paste it.

- [ ] **A4. `--allow-duplicate` writes anyway, with the warning kept.**
      ```
      simplex memory write --db-only --scope global --allow-duplicate --content "checklist 094: the push guard hook denies publishing project branches from the brain repo again"
      ```
      Pass: a line `WARN near-duplicate of #<N> (100% overlap, scope global): "checklist 094:
      the push guard hook denies publishing project branches from the brain repo" — consider
      --supersedes <N> or ``simplex memory retire <N> --reason ...``` (stderr, so it may print
      before or after the OK line), and `OK Memory entry created with ID <M>` — write M
      here: ____ <!-- src: memory_write.py check_duplicate warning; allow_duplicate branch -->
      Fail: an `ERROR` line, or no WARN line at all. Paste the lines.

- [ ] **A5. `--supersedes` is the consolidating exit and skips the check.**
      ```
      simplex memory write --db-only --scope global --supersedes <N> --content "checklist 094: the push guard hook denies publishing project branches from the brain repo (superseded)"
      ```
      Pass: `OK Memory entry created with ID <P>, superseding #<N>` and NO `WARN` line
      (the twin is the entry being replaced — the guard does not run). Write P here: ____
      <!-- src: memory_write.py _db_write: supersedes branch bypasses check_duplicate -->
      Fail: a WARN line, an `ERROR` line, or an OK line without `superseding`. Paste it.

## B. The warning band

- [ ] **B1. Partial overlap warns and writes.**
      ```
      simplex memory write --db-only --scope global --content "checklist 094: the push guard hook denies publishing feature branches to origin"
      ```
      Pass: `WARN near-duplicate of #<M> (80% overlap, scope global): "checklist 094: the push
      guard hook denies publishing project branches from the brain repo again" — consider …`
      (8 of 10 content words; #<P> is an equally good hit and either id is a pass — ties go
      to the lower id) and `OK Memory entry created with ID <Q>` — write Q here: ____
      <!-- src: memory_write.py check_duplicate: DUP_WARN_COVERAGE = 0.6 <= 0.8 < 0.85 -->
      Fail: an `ERROR Refused` line (the warn band refused), or no WARN. Paste the lines.

- [ ] **B2. Unrelated content writes silently.**
      ```
      simplex memory write --db-only --scope global --content "checklist 094: the kettle whistles when the cat sits on the windowsill"
      ```
      Pass: `OK Memory entry created with ID <R>` with no WARN line. Write R here: ____
      Fail: a WARN or ERROR line. Paste it.

## C. Every verdict is in hooks.db

- [ ] **C1.**
      ```
      python -c "import sqlite3;c=sqlite3.connect('database/hooks.db');print(sorted(c.execute(\"select outcome,count(*) from hook_events where hook='memory_write' and check_name='dup' and created_at > datetime('now','-1 day') group by outcome\").fetchall()))"
      ```
      Pass: a list containing `('clean', …)`, `('refused', …)` and `('warned', …)` — with at
      least `refused` ≥ 2 (A2, A3) and `warned` ≥ 2 (A4, B1) from this round.
      <!-- src: memory_write.py _log_dup -> hook_state.log_event('memory_write', None, 'dup', outcome) -->
      Expected — do not report: counts above the minimums — other writes today also log.
      Fail: any of the three outcomes missing. Paste the list.

## D. Cleanup — retire the checklist's rows

- [ ] **D1.**
      ```
      simplex memory retire <M> --reason "checklist 094 cleanup"
      simplex memory retire <P> --reason "checklist 094 cleanup"
      simplex memory retire <Q> --reason "checklist 094 cleanup"
      simplex memory retire <R> --reason "checklist 094 cleanup"
      python -c "import sqlite3;c=sqlite3.connect('database/memory/memory.db');print(c.execute(\"select count(*) from memory_entries where content like 'checklist 094:%' and is_active=1\").fetchone()[0])"
      ```
      Pass: four `OK retired #…` lines, then `0` (#<N> was closed by A5).
      Fail: any `ERROR`, or a count above 0. Paste the lines.

---

## Known limits

- The cross-project warn band (a twin in another project's pool) needs a second project
  scope and is covered by `tests/test_memory_write.py::test_hit_in_another_project_only_warns`
  only.
- The "fewer than 6 content words never refuses" rule is covered by
  `tests/test_memory_write.py::test_short_entry_high_overlap_warns_not_refuses` only.
- The distiller's near-duplicate hint now runs through the same scan; it is exercised by
  `tests/test_distiller.py` and not by a step here (it needs pending candidates).
- Thresholds (0.85 / 0.6 / 6 words) are a first calibration; the hooks.db rows from C1 are
  the data a later retune would use.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex memory write --db-only … [--allow-duplicate] [--supersedes ID]` | **Writes memory.db** unless refused; runs the guard first (a local scan, no model call); `--db-only` skips the daily-log line |
| `python -c "import sqlite3; …memory.db…"` | Read-only row count for `checklist 094:` entries |
| `python -c "import sqlite3; …hooks.db…"` | Read-only: guard verdict counts from the hook event log |
| `simplex memory retire ID --reason "…"` | **Writes memory.db**: closes the entry, reason on the row |

Nothing here writes anything unless a step says so.
