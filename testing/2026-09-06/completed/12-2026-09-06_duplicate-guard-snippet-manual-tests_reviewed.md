# Duplicate-guard snippet on a word boundary — manual tests (SIMP-D2-101)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `12-2026-09-06_duplicate-guard-snippet-manual-tests_reviewed.md`. Ticket SIMP-D2-101 closes only on your marks.

**Verified against:** ef092eb (the working tree also carried untracked reviewer notes —
`random_docs/`, `.hermes_scratch_*.py` — which are not under test)
**Covers:** src/utils/agent_skills/memory/memory_db.py
**Branch under test:** feature/SIMP-D2-093-memory-hygiene — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Round 08 showed every guard message quoting the matched entry as `…from the b` — cut at 80
characters mid-word. The snippet now ends on the last whole word under 100 characters, with
an ellipsis when anything was dropped. Two steps, one entry, retired at the end.

## Prerequisites

- [ x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
- [ x] `git branch --show-current` prints `feature/SIMP-D2-093-memory-hygiene`.
- [ ] `git log --oneline -1 ef092eb` prints one line starting `ef092eb fix: duplicate-guard snippets end on a word boundary`.

---
evidence:
$ git log --oneline -1 ef092eb
ef092eb fix: duplicate-guard snippets end on a word boundary with an ellipsis, up to 100 chars - round 08 showed every hit as ...from the b (SIMP-D2-101)
(venv)

## A. The snippet

- [x ] **A1. Seed a long entry, then trip the guard with a near-verbatim twin.**
      ```
      simplex memory write --db-only --scope global --type fact --importance 3 --content "checklist 101: the push guard hook denies publishing project branches from the brain repo and never lets a project branch reach origin" | head -1; simplex memory write --db-only --scope global --content "checklist 101: the push guard hook denies publishing project branches from the brain repo and never lets a project branch reach origin again"; echo "exit=$?"
      ```
      Pass: `OK Memory entry created with ID …`, then an `ERROR Refused: near-duplicate of
      #… (100% of this entry's words are already in it, scope global): "checklist 101: the push
      guard hook denies publishing project branches from the brain repo and never…" — if this
      replaces it, …` line and `exit=1`. The quoted snippet ends exactly `and never…` (100
      characters, last whole word, ellipsis) — not `…from the b`.
      <!-- src: memory_db.py _snippet, SNIPPET_CHARS = 100; memory_write.py check_duplicate refusal message -->
      Fail: a snippet ending mid-word or without the ellipsis. Paste the ERROR line.
evidence:
$ simplex memory write --db-only --scope global --type fact --importance 3 --content "checklist 101: the push guard hook denies publishing project branches from the brain repo and never lets a project branch reach origin" | head -1; simplex memory write --db-only --scope global --content "checklist 101: the push guard hook denies publishing project branches from the brain repo and never lets a project branch reach origin again"; echo "exit=$?"
WARN near-duplicate of #159 (60% overlap, scope animal-town — another project's pool, not consolidated): "PUSH-GUARD PLAN v2, DECIDED 2026-08-03 (plans/2026-08-04_push-guard-hook.md is the single…" — consider --supersedes 159 or `simplex memo
ry retire 159 --reason ...`
OK Memory entry created with ID 331
ERROR Refused: near-duplicate of #331 (100% of this entry's words are already in it, scope global): "checklist 101: the push guard hook denies publishing project branches from the brain repo and never…" — if this replaces it, rerun with --sup
ersedes 331; if both should exist, rerun with --allow-duplicate.
exit=1
(venv)

- [x ] **A2. Cleanup.**
      ```
      simplex memory retire $(python -c "import sqlite3;r=sqlite3.connect('database/memory/memory.db').execute(\"select id from memory_entries where content like 'checklist 101:%' and is_active=1 order by id desc limit 1\").fetchone();print(r[0] if r else 0)") --reason "checklist 101 cleanup"; python -c "import sqlite3;c=sqlite3.connect('database/memory/memory.db');print(c.execute(\"select count(*) from memory_entries where content like 'checklist 101:%' and is_active=1\").fetchone()[0])"
      ```
      Pass: `OK retired #…: checklist 101 cleanup` then `0`.
      Fail: `ERROR …` or a count above 0. Paste the lines.
evidence:
$ simplex memory retire $(python -c "import sqlite3;r=sqlite3.connect('database/memory/memory.db').execute(\"select id from memory_entries where content like 'checklist 101:%' and is_active=1 order by id desc limit 1\").fetchone();print(r[0] if r else 0)") --reason "checklist 101 cleanup"; python -c "import sqlite3;c=sqlite3.connect('database/memory/memory.db');print(c.execute(\"select count(*) from memory_entries where content like 'checklist 101:%' and is_active=1\").fetchone()[0])"
OK retired #331: checklist 101 cleanup
0
(venv)

---

## Known limits

- Entries shorter than 100 characters are shown whole (no ellipsis); covered by
  `tests/test_memory_db.py::test_find_similar_entries_reports_coverage_scope_and_snippet`.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex memory write --db-only …` | **Writes memory.db** unless the guard refuses; `head -1` keeps only the OK line of the seed |
| `simplex memory retire ID --reason "…"` | **Writes memory.db**: closes the entry, reason on the row |
| `python -c "import sqlite3; …"` | Read-only id lookup / row count |

Nothing here writes anything unless a step says so.
