# Memory near-duplicate guard — manual tests (SIMP-D2-094)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `08-2026-09-06_memory-duplicate-guard-manual-tests_reviewed.md`. Ticket SIMP-D2-094 closes only on your marks.

**Verified against:** bf0456a (the 098 fix: six content tokens before either band applies; the
working tree also carried untracked reviewer notes — `random_docs/`, `.hermes_scratch_*.py` —
which are not under test)
**Covers:** src/utils/agent_skills/memory/memory_write.py, src/utils/agent_skills/memory/memory_db.py, src/utils/agent_skills/memory/distiller.py
**Branch under test:** feature/SIMP-D2-093-memory-hygiene — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Re-issued 2026-09-06 after round 07 showed that `<N>`-style placeholders inside commands do
not survive a paste (SIMP-D2-096): every command below runs exactly as written. Ids are
captured into shell variables by the `idof` helper defined in the prerequisites — run the
whole round in ONE terminal window, or re-run the helper line if you open a new one.

This round proves that `simplex memory write` now checks memory.db for an existing entry that
already holds most of the new entry's words before writing: a near-verbatim twin of a visible
entry is REFUSED (nothing written) with the two exits named, a partial overlap or a twin in
another project's pool only WARNS, `--allow-duplicate` and `--supersedes` are the ways
through, and every verdict lands in hooks.db. Every entry this checklist creates starts with
`checklist 094:` and is retired in section D; retired rows stay in memory.db as inactive
history (expected).

Coverage, the number the guard scores, is the share of the NEW entry's content words (stop
words removed) that one existing entry already contains — absolute, not relative to the rest
of the pool; entries under six content words are never judged. <!-- src: memory_db.py find_similar_entries docstring, DUP_MIN_TOKENS = 6 -->

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell is NOT suitable for this round (the `idof` helper is a bash function).
- [ ] `git branch --show-current` prints `feature/SIMP-D2-093-memory-hygiene`.
- [ ] `git log --oneline -1 bf0456a` prints one line starting `bf0456a fix: duplicate guard needs six content tokens`.
- [ ] Define the id helper (read-only: it looks an id up by exact content):
      ```
      idof() { python -c "import sqlite3,sys;r=sqlite3.connect('database/memory/memory.db').execute('select id from memory_entries where content=? order by id desc limit 1',(sys.argv[1],)).fetchone();print(r[0] if r else 'none')" "$1"; }; type idof | head -1
      ```
      Pass: `idof is a function`.
      Fail: anything else — paste it; nothing below will work without it.

---

## A. The refusal band

- [ ] **A1. Seed the entry the guard will protect, capture its id.**
      ```
      simplex memory write --db-only --scope global --type fact --importance 3 --content "checklist 094: the push guard hook denies publishing project branches from the brain repo"; N=$(idof "checklist 094: the push guard hook denies publishing project branches from the brain repo"); echo "N=$N"
      ```
      Pass: an `OK Memory entry created with ID …` line, JSON, then `N=<a number>` — write
      the number here: ____ <!-- src: memory_db.py _insert_entry message; _common.py cli_finish -->
      Expected — do not report: no WARN is expected here (measured on D2 on 2026-09-06: the
      closest existing entry shares 55% of these words, under the 60% warn band); if your
      memory.db differs and a `WARN near-duplicate of #…` line prints, it does not stop the
      write. If you already ran round 08 once, the write says `Duplicate content already
      exists` in its JSON and `N=` still resolves to the earlier row — also fine.
      Fail: an `ERROR …` line or `N=none`. Paste it.

- [ ] **A2. A near-verbatim rewrite of a visible entry is refused, nothing written.**
      ```
      simplex memory write --db-only --scope global --content "checklist 094: the push guard hook denies publishing project branches from the brain repo again"; echo "exit=$?"; idof "checklist 094: the push guard hook denies publishing project branches from the brain repo again"
      ```
      Pass: `ERROR Refused: near-duplicate of #<your N> (100% of this entry's words are already in
      it, scope global): "checklist 094: the push guard hook denies publishing project
      branches from the brain repo" — if this replaces it, rerun with --supersedes <your N>; if
      both should exist, rerun with --allow-duplicate.` then `exit=1`, then `none` (nothing
      landed). (11 of the new entry's 11 content words are in the seed; "again" is not a
      content word.) <!-- src: memory_write.py check_duplicate refusal message; DUP_REFUSE_COVERAGE = 0.85 -->
      Fail: an `OK` line, `ERROR Unknown error`, `exit=0`, or a number instead of `none`. Paste it.

- [ ] **A3. A project-scoped write hitting a GLOBAL entry names the widen exit.**
      ```
      simplex memory write --db-only --scope animal-town --content "checklist 094: the push guard hook denies publishing project branches from the brain repo again"; echo "exit=$?"
      ```
      Pass: an `ERROR Refused: near-duplicate of #<your N> …` line whose first exit reads
      `rerun with --supersedes <your N> --scope global` (a project-scoped successor may not
      narrow a global fact — the exit widens instead), then `exit=1`.
      <!-- src: memory_write.py check_duplicate: replace = '--supersedes ID --scope global' when the hit is global -->
      Fail: `--supersedes <your N>;` without `--scope global`, or an `OK` line. Paste it.

- [ ] **A4. `--allow-duplicate` writes anyway, with the warning kept.**
      ```
      simplex memory write --db-only --scope global --allow-duplicate --content "checklist 094: the push guard hook denies publishing project branches from the brain repo again"; M=$(idof "checklist 094: the push guard hook denies publishing project branches from the brain repo again"); echo "M=$M"
      ```
      Pass: a line `WARN near-duplicate of #<your N> (100% overlap, scope global): "checklist 094:
      the push guard hook denies publishing project branches from the brain repo" — consider
      --supersedes <your N> or ``simplex memory retire <your N> --reason ...``` (stderr, so it may
      print before or after the OK line), an `OK Memory entry created with ID …` line, and
      `M=<a number>` — write it here: ____ <!-- src: memory_write.py check_duplicate warning; allow_duplicate branch -->
      Fail: an `ERROR` line, no WARN line, or `M=none`. Paste the lines.

- [ ] **A5. `--supersedes` is the consolidating exit and skips the check.**
      ```
      simplex memory write --db-only --scope global --supersedes $N --content "checklist 094: the push guard hook denies publishing project branches from the brain repo (superseded)"; P=$(idof "checklist 094: the push guard hook denies publishing project branches from the brain repo (superseded)"); echo "P=$P"
      ```
      Pass: `OK Memory entry created with ID …, superseding #<your N>`, NO `WARN` line (the
      twin is the entry being replaced — the guard does not run), then `P=<a number>` —
      write it here: ____ <!-- src: memory_write.py _db_write: supersedes branch bypasses check_duplicate -->
      Fail: a WARN line, an `ERROR` line, an OK line without `superseding`, or `P=none`. Paste it.

## B. The warning band

- [ ] **B1. Partial overlap warns and writes.**
      ```
      simplex memory write --db-only --scope global --content "checklist 094: the push guard hook denies publishing feature branches to origin"; Q=$(idof "checklist 094: the push guard hook denies publishing feature branches to origin"); echo "Q=$Q"
      ```
      Pass: `WARN near-duplicate of #<your M> (80% overlap, scope global): "checklist 094: the
      push guard hook denies publishing project branches from the brain repo again" —
      consider …` (8 of 10 content words; `#<your P>` is an equally good hit and either id is a
      pass — ties go to the lower id), an OK line, then `Q=<a number>` — write it here: ____
      <!-- src: memory_write.py check_duplicate: DUP_WARN_COVERAGE = 0.6 <= 0.8 < 0.85 -->
      Fail: an `ERROR Refused` line (the warn band refused), no WARN, or `Q=none`. Paste the lines.

- [ ] **B2. Unrelated content writes silently.**
      ```
      simplex memory write --db-only --scope global --content "checklist 094: the kettle whistles when the cat sits on the windowsill"; R=$(idof "checklist 094: the kettle whistles when the cat sits on the windowsill"); echo "R=$R"
      ```
      Pass: an OK line with no WARN line, then `R=<a number>` — write it here: ____
      Fail: a WARN or ERROR line, or `R=none`. Paste it.

- [ ] **B3. Fewer than six content words are never judged (the round-07 finding, SIMP-D2-098).**
      ```
      simplex memory write --db-only --scope global --type decision --importance 3 --content "checklist 094: decided today"; S=$(idof "checklist 094: decided today"); echo "S=$S"
      ```
      Pass: an OK line with NO `WARN` line (four content words: `checklist`, `094`, `decided`,
      `today` — under the six-word floor, so no entry is compared), then `S=<a number>`.
      <!-- src: memory_db.py find_similar_entries: len(q) < DUP_MIN_TOKENS -> [] -->
      Fail: a `WARN near-duplicate …` line. Paste it.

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
      for id in $M $P $Q $R $S; do simplex memory retire $id --reason "checklist 094 cleanup"; done; python -c "import sqlite3;c=sqlite3.connect('database/memory/memory.db');print(c.execute(\"select count(*) from memory_entries where content like 'checklist 094:%' and is_active=1\").fetchone()[0])"
      ```
      Pass: five `OK retired #…` lines, then `0` (the seed was closed by A5).
      Fail: any `ERROR`, or a count above 0 — paste the lines; a stray row can be retired by
      hand with `simplex memory retire $(idof "<its exact content>") --reason "checklist 094 cleanup"`.

---

## Known limits

- The cross-project warn band (a twin in another project's pool) needs a second project
  scope and is covered by `tests/test_memory_write.py::test_hit_in_another_project_only_warns`
  only.
- The distiller's near-duplicate hint now runs through the same scan; it is exercised by
  `tests/test_distiller.py` and not by a step here (it needs pending candidates).
- Thresholds (0.85 / 0.6 / 6 words) are a first calibration; the hooks.db rows from C1 are
  the data a later retune would use.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `idof "<exact content>"` | Read-only bash helper (prerequisites): prints the newest memory.db id with that exact content, or `none` |
| `simplex memory write --db-only … [--allow-duplicate] [--supersedes ID]` | **Writes memory.db** unless refused; runs the guard first (a local scan, no model call); `--db-only` skips the daily-log line |
| `python -c "import sqlite3; …memory.db…"` | Read-only row count for `checklist 094:` entries |
| `python -c "import sqlite3; …hooks.db…"` | Read-only: guard verdict counts from the hook event log |
| `simplex memory retire ID --reason "…"` | **Writes memory.db**: closes the entry, reason on the row |

Nothing here writes anything unless a step says so.
