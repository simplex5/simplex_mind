# Memory supersede / retire / authored_at — manual tests (SIMP-D2-093)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `07-2026-09-06_memory-supersede-retire-manual-tests_reviewed.md`. Ticket SIMP-D2-093 closes only on your marks.

**Verified against:** c7d13918b51cdb920552ef8beeab5e6761ba5049 (the working tree also carried
untracked reviewer notes — `random_docs/`, `.hermes_scratch_*.py` — which are not under test)
**Covers:** src/utils/agent_skills/memory/memory_db.py, src/utils/agent_skills/memory/memory_write.py, src/utils/agent_skills/memory/memory_retire.py, src/utils/agent_skills/memory/memory_read.py, src/utils/agent_skills/memory/memory_recall.py, src/utils/agent_skills/memory/distiller.py, src/utils/agent_skills/memory/session_digest.py, src/simplex_cli/cli.py
**Branch under test:** feature/SIMP-D2-093-memory-hygiene — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

This round proves the three memory-hygiene operations adopted from the MemPalace evaluation:
an entry can be **superseded** (the replacement is written and the old row closed in one
transaction, with a scope rule), **retired** (closed with a reason, no successor), and
**dated by when it was decided** (`authored_at`) so the digest stops treating late filings as
fresh. Every entry this checklist creates starts with `checklist 093:` and is retired again in
section E; retired rows stay in memory.db as inactive history (expected — nothing is deleted).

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
      current branch.` — expected, do not report: this feature branch is local-only (brain
      branches other than master/develop are never pushed).

Re-running a `memory write` step with the exact same text prints `OK Memory written
successfully` but the JSON below it says `"error": "Duplicate content already exists"` and
no new ID is minted — expected, do not report (exact-text dedup predates this ticket); add a
word to the content if you need a fresh row. <!-- src: memory_write.py write_to_memory 'Duplicate' -->

---

## A. Schema and the supersede chain

- [ ] **A1. memory.db is on schema v4.**
      ```
      python -c "import sqlite3;c=sqlite3.connect('database/memory/memory.db');print(c.execute('pragma user_version').fetchone()[0], c.execute('select count(*) from memory_entries where authored_at is null').fetchone()[0])"
      ```
      Pass: `4 0` — version 4, every row has an `authored_at`.
      <!-- src: memory_db.py _migration_4_supersede_authored, MIGRATIONS -->
      Fail: `3 …` (migration did not run — any `simplex memory …` write or read applies it;
      rerun after A2) or a non-zero second number. Paste the line.

- [ ] **A2. Write the entry that will be superseded.**
      ```
      simplex memory write --db-only --scope global --type fact --importance 7 --content "checklist 093: widget X is broken on Windows"
      ```
      Pass: first line `OK Memory entry created with ID <N>` — write N here: ____
      <!-- src: memory_db.py _insert_entry message; _common.py cli_finish -->
      Fail: an `ERROR …` line. Paste it.

- [ ] **A3. Supersede it.**
      ```
      simplex memory write --db-only --scope global --type fact --importance 7 --supersedes <N> --content "checklist 093: widget X was fixed on 2026-09-06"
      ```
      (N from A2.) Pass: first line `OK Memory entry created with ID <M>, superseding #<N>`
      — write M here: ____ <!-- src: memory_db.py supersede_entry message -->
      Fail: `ERROR …` or an OK line without `superseding`. Paste it.

- [ ] **A4. The chain is visible from the new entry.**
      ```
      simplex memory read --id <M>
      ```
      Pass, in this order: <!-- src: memory_read.py describe_entry, _entry_line -->
      ```
      #<M> [fact, importance 7, scope global, authored 2026-09-06, active]
      checklist 093: widget X was fixed on 2026-09-06
        context: supersedes #<N>
        supersedes #<N> (authored 2026-09-06): checklist 093: widget X is broken on Windows
      ```
      Fail: no `supersedes` lines, or `retired` on the first line. Paste the block.

- [ ] **A5. …and from the old entry, which is now closed.**
      ```
      simplex memory read --id <N>
      ```
      Pass: first line ends `authored 2026-09-06, retired]` and the block ends with
      `  superseded by #<M> (authored 2026-09-06): checklist 093: widget X was fixed on 2026-09-06`.
      Expected — do not report: the state word is `retired` for every closed row, whether it
      was superseded or retired with a reason; the `superseded by` line is what says which.
      <!-- src: memory_read.py _entry_line: 'active' if is_active else 'retired' -->
      Fail: `active]` on the first line, or no `superseded by` line. Paste the block.

- [ ] **A6. The closed entry is out of the recall pool; the successor is in it.**
      ```
      simplex memory explain "checklist 093 widget broken windows"
      ```
      Pass: `signal tokens:` lists `checklist, widget, broken, windows`; under `ADMITTED:` a
      line starting `#<M> kw b=1.00 cov=0.50` (the `c=` value varies); `#<N>` appears
      NOWHERE in the output — not under ADMITTED, not under REJECTED — because
      `scope_predicate()` excludes inactive rows before scoring.
      <!-- src: memory_recall.py candidates + memory_db.py scope_predicate; explain output _verdict -->
      Expected — do not report: `pool: … candidates` is whatever your memory.db holds, and a
      SECOND admitted line for an unrelated existing entry that shares `checklist` and
      `windows` is normal (the hook admits up to two; `emb=skipped(strong-keywords)` says
      keywords alone filled both slots). Only #<M> present and #<N> absent are asserted.
      Fail: any line containing `#<N>`, or no `#<M>` line under ADMITTED. Paste the block.

- [ ] **A7. A superseded entry cannot be superseded twice.**
      ```
      simplex memory write --db-only --scope global --content "checklist 093: third version" --supersedes <N>; echo "exit=$?"
      ```
      Pass: `ERROR Memory entry <N> is already superseded by #<M>` then `exit=1`, and
      `simplex memory read --id <M>` still shows exactly one `supersedes` line (nothing
      was written). <!-- src: memory_db.py supersede_entry 'already superseded'; memory_write.py results['error'] -->
      Fail: an `OK` line, `ERROR Unknown error`, or `exit=0`. Paste it.

- [ ] **A8. Narrowing a global entry to one project is refused, with the exit named.**
      ```
      simplex memory write --db-only --scope animal-town --content "checklist 093: narrowed copy" --supersedes <M>; echo "exit=$?"
      ```
      Pass: `ERROR Refused: #<M> is global and the replacement is scoped to 'animal-town' —
      narrowing would hide the fact from every other project. Pass --scope global to replace
      it, or write the new entry without --supersedes.` then `exit=1`.
      <!-- src: memory_db.py supersede_entry narrowing branch -->
      Fail: an `OK` line or a different message. Paste it.

## B. Retire

- [ ] **B1. Retire the successor with a reason.**
      ```
      simplex memory retire <M> --reason "checklist 093 cleanup A"
      ```
      Pass: `OK retired #<M>: checklist 093 cleanup A`. <!-- src: memory_retire.py main -->
      Fail: `ERROR …`. Paste it.

- [ ] **B2. The reason is on the row and the row is closed.**
      ```
      simplex memory read --id <M>
      ```
      Pass: first line ends `retired]` and the context line reads
      `  context: supersedes #<N>; retired 2026-09-06: checklist 093 cleanup A`
      (the date is the day you run this). <!-- src: memory_db.py retire_entry note -->
      Fail: `active]`, or no `retired …:` in the context line. Paste the block.

- [ ] **B3. Retiring twice, or a missing id, is refused and exits 1.**
      ```
      simplex memory retire <M> --reason "again"; echo "exit=$?"
      simplex memory retire 999999 --reason "none"; echo "exit=$?"
      ```
      Pass: `ERROR Memory entry <M> is already inactive` / `exit=1`, then
      `ERROR Memory entry 999999 not found` / `exit=1`. <!-- src: memory_db.py retire_entry -->
      Fail: any `OK` line or `exit=0`. Paste the lines.

- [ ] **B4. `--reason` is mandatory.**
      ```
      simplex memory retire 999999; echo "exit=$?"
      ```
      Pass: an argparse usage error naming `--reason` (`error: the following arguments are
      required: --reason`) and `exit=2`. <!-- src: memory_retire.py argparse required=True -->
      Fail: `exit=0` or `exit=1`. Paste the last line.

## C. authored_at — dated by when it was decided

- [ ] **C1. A decision from July, filed today.**
      ```
      simplex memory write --db-only --scope global --type decision --importance 3 --authored 2026-07-01 --content "checklist 093: decided in July, filed today"
      ```
      Pass: `OK Memory entry created with ID <P>` — write P here: ____
      Then `simplex memory read --id <P>` first line contains `authored 2026-07-01`.
      <!-- src: memory_db.py normalize_datetime, _insert_entry COALESCE(?, CURRENT_TIMESTAMP) -->
      Fail: `authored 2026-09-…` (today) on that line. Paste it.

- [ ] **C2. A control decision, dated today.**
      ```
      simplex memory write --db-only --scope global --type decision --importance 3 --content "checklist 093: decided today"
      ```
      Pass: `OK Memory entry created with ID <Q>` — write Q here: ____
      Fail: `ERROR …`. Paste it.

- [ ] **C3. The digest lists the control and not the July decision.**
      ```
      simplex digest | grep "checklist 093"
      ```
      Pass: exactly one line, `- [<today YYYY-MM-DD>] checklist 093: decided today`.
      The July one is absent because Recent Decisions filters on `authored_at`, not on the
      filing date. <!-- src: session_digest.py _decided_at, _get_recent_decisions cutoff -->
      Expected — do not report: `simplex digest` prints the whole session digest first;
      the grep keeps only these lines.
      Fail: a `decided in July` line, or no line at all. Paste the output.

- [ ] **C4. A bad date is refused, nothing written.**
      ```
      simplex memory write --db-only --scope global --content "checklist 093: bad date" --authored yesterday; echo "exit=$?"
      ```
      Pass: `ERROR Invalid authored_at: unrecognised date 'yesterday' — use YYYY-MM-DD or
      YYYY-MM-DD HH:MM:SS` and `exit=1`. <!-- src: memory_db.py normalize_datetime ValueError; _insert_entry -->
      Fail: an `OK` line. Paste it.

## D. Distiller dates its candidates (only if any are pending)

- [ ] **D1. Review line carries the session date.**
      ```
      simplex distill --review
      ```
      Pass: either `No pending memory candidates.` (expected — do not report; skip this
      step, mark it `[x]` and write "none pending"), or every candidate line reads
      `<id>  [<type> imp <n> scope <s> session <8 chars> of <YYYY-MM-DD>]…`.
      <!-- src: distiller.py review(), session_date() -->
      No spend: `--review` reads the local queue only.
      Fail: candidate lines without ` of <date>`. Paste one.

## E. Cleanup — retire the checklist's rows

- [ ] **E1.**
      ```
      simplex memory retire <P> --reason "checklist 093 cleanup"
      simplex memory retire <Q> --reason "checklist 093 cleanup"
      simplex digest | grep -c "checklist 093"
      ```
      Pass: two `OK retired #…` lines, then `0`. (<N> was closed by A3 and <M> by B1.)
      Fail: any `ERROR`, or a count above 0. Paste the lines.

---

## Known limits

- The recall hook's injected header `(supersedes #N — the earlier entry is retired)` is
  produced only inside a live prompt (`memory_recall.py _render`) and is covered by
  `tests/test_memory_recall.py`; `simplex memory explain` does not print that header.
- The cross-project refusal (old entry in project A, replacement scoped to project B) needs
  two project scopes and is covered by `tests/test_memory_db.py::test_supersede_scope_rules`
  only.
- The distiller dating path (D1) is asserted in `tests/test_distiller.py`; D1 here only
  checks the review line when candidates happen to be pending.
- The near-duplicate guard on `memory write` is ticket SIMP-D2-094, not this round.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `python -c "import sqlite3; …pragma user_version…"` | Read-only: prints the memory.db schema version and null-authored_at count |
| `simplex memory write --db-only … [--supersedes ID] [--authored DATE]` | **Writes memory.db** (no daily-log line with `--db-only`); with `--supersedes` also closes the old row in the same transaction; a refusal writes nothing |
| `simplex memory read --id ID` | Read-only: one entry with its supersede chain and context line |
| `simplex memory explain "<prompt>"` | Read-only replay of the recall decision; runs the local embedding model (~1 s), no API spend |
| `simplex memory retire ID --reason "…"` | **Writes memory.db**: closes the entry, reason on the row |
| `simplex digest` | Read-only session digest as plain text (same content the SessionStart hook injects) |
| `simplex distill --review` | Read-only: lists pending distiller candidates from the local queue; no model call |

Nothing here writes anything unless a step says so.
