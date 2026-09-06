# Memory supersede / retire / authored_at — re-run of the unexecuted round-07 steps (SIMP-D2-093)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `10-2026-09-06_memory-supersede-retire-rerun-manual-tests_reviewed.md`. Ticket SIMP-D2-093 closes only on your marks.

**Verified against:** bf0456a (carries the SIMP-D2-097 digest fix that step C1 needs; the
working tree also carried untracked reviewer notes — `random_docs/`, `.hermes_scratch_*.py` —
which are not under test)
**Covers:** src/utils/agent_skills/memory/memory_db.py, src/utils/agent_skills/memory/memory_write.py, src/utils/agent_skills/memory/memory_retire.py, src/utils/agent_skills/memory/memory_read.py, src/utils/agent_skills/memory/session_digest.py
**Branch under test:** feature/SIMP-D2-093-memory-hygiene — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Round 07 passed A1, A2, A6, B4, C1, C2, C4 and D1; its other nine steps never ran because
their commands carried `<N>`/`<M>` placeholders that bash read as redirects (my authoring
defect, SIMP-D2-096). This round re-issues exactly those steps with every command runnable
as pasted. It starts from the rows round 07 left behind — #318 (the seed), #319 (the July
decision) and #320 (the control) are still active in your memory.db — and ends by retiring
all of them. Run the whole round in ONE bash terminal: ids live in shell variables.

## Prerequisites

- [ x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell is NOT suitable for this round (the `idof` helper is a bash function).
- [ x] `git branch --show-current` prints `feature/SIMP-D2-093-memory-hygiene`.
- [ x] `git log --oneline -1 bf0456a` prints one line starting `bf0456a fix: duplicate guard needs six content tokens`.
evidence:
$ git log --oneline -1 bf0456a
bf0456a fix: duplicate guard needs six content tokens before either band applies (was four) - round 07 step C2 warned at 100 percent overlap on a 4-word entry whose every word occurred in a longer, unrelated one (SIMP-D2-098)
(venv)

- [x ] Define the id helper (read-only: it looks an id up by exact content) and resolve the seed:
      ```
      idof() { python -c "import sqlite3,sys;r=sqlite3.connect('database/memory/memory.db').execute('select id from memory_entries where content=? order by id desc limit 1',(sys.argv[1],)).fetchone();print(r[0] if r else 'none')" "$1"; }; N=$(idof "checklist 093: widget X is broken on Windows"); echo "N=$N"
      ```
      Pass: `N=318` (the row round 07 step A2 created; a different number is fine if you
      recreated it — write it here: ____). <!-- src: round 07 evidence: 'OK Memory entry created with ID 318' -->
      Fail: `N=none` — paste it; re-run round 07 step A2 first, then this line again.

---
evidence:
$ idof() { python -c "import sqlite3,sys;r=sqlite3.connect('database/memory/memory.db').execute('select id from memory_entries where content=? order by id desc limit 1',(sys.argv[1],)).fetchone();print(r[0] if r else 'none')" "$1"; }; N=$(idof "checklist 093: widget X is broken on Windows"); echo "N=$N"
N=318
(venv)

## A. The supersede chain

- [ x] **A1. Supersede the seed, capture the successor's id.**
      ```
      simplex memory write --db-only --scope global --type fact --importance 7 --supersedes $N --content "checklist 093: widget X was fixed on 2026-09-06"; M=$(idof "checklist 093: widget X was fixed on 2026-09-06"); echo "M=$M"
      ```
      Pass: first line `OK Memory entry created with ID …, superseding #318` (your N), JSON,
      then `M=<a number>` — write it here: ____ <!-- src: memory_db.py supersede_entry message -->
      Fail: `ERROR …`, an OK line without `superseding`, or `M=none`. Paste it.
evidence:
$ simplex memory write --db-only --scope global --type fact --importance 7 --supersedes $N --content "checklist 093: widget X was fixed on 2026-09-06"; M=$(idof "checklist 093: widget X was fixed on 2026-09-06"); echo "M=$M"
OK Memory entry created with ID 328, superseding #318
{
  "success": true,
  "log_result": null,
  "db_result": {
    "success": true,
    "entry": {
      "id": 328,
      "type": "fact",
      "content": "checklist 093: widget X was fixed on 2026-09-06",
      "content_hash": "4274b774f3aec574",
      "source": "session",
      "confidence": 1.0,
      "importance": 7,
      "created_at": "2026-09-06 23:08:39",
      "updated_at": "2026-09-06 23:08:39",
      "last_accessed": null,
      "access_count": 0,
      "embedding": null,
      "embedding_model": null,
      "tags": null,
      "context": "supersedes #318",
      "expires_at": null,
      "is_active": 1,
      "scope": "global",
      "provenance": "agent",
      "superseded_by": null,
      "authored_at": "2026-09-06 23:08:39"
    },
    "message": "Memory entry created with ID 328, superseding #318",
    "superseded": 318
  },
  "message": "Memory entry created with ID 328, superseding #318",
  "embed_result": {
    "success": true,
    "entry_id": 328,
    "content_preview": "checklist 093: widget X was fixed on 2026-09-06",
    "dimensions": 384,
    "tokens_used": 0,
    "model": "BAAI/bge-small-en-v1.5"
  }
}
M=328
(venv)

- [x ] **A2. The chain is visible from the new entry.**
      ```
      simplex memory read --id $M
      ```
      Pass, in this order (your M and N in place of the ids): <!-- src: memory_read.py describe_entry, _entry_line -->
      ```
      #M [fact, importance 7, scope global, authored 2026-09-06, active]
      checklist 093: widget X was fixed on 2026-09-06
        context: supersedes #318
        supersedes #318 (authored 2026-09-06): checklist 093: widget X is broken on Windows
      ```
      Fail: no `supersedes` lines, or `retired` on the first line. Paste the block.
evidence:
$ simplex memory read --id $M
#328 [fact, importance 7, scope global, authored 2026-09-06, active]
checklist 093: widget X was fixed on 2026-09-06
  context: supersedes #318
  supersedes #318 (authored 2026-09-06): checklist 093: widget X is broken on Windows
(venv)

- [x ] **A3. …and from the old entry, which is now closed.**
      ```
      simplex memory read --id $N
      ```
      Pass: first line ends `authored 2026-09-06, retired]` and the block ends with
      `  superseded by #M (authored 2026-09-06): checklist 093: widget X was fixed on 2026-09-06`
      (your M). Expected — do not report: the state word is `retired` for every closed row,
      whether it was superseded or retired with a reason; the `superseded by` line says which.
      <!-- src: memory_read.py _entry_line: 'active' if is_active else 'retired' -->
      Fail: `active]` on the first line, or no `superseded by` line. Paste the block.
evidence:
$ simplex memory read --id $N
#318 [fact, importance 7, scope global, authored 2026-09-06, retired]
checklist 093: widget X is broken on Windows
  superseded by #328 (authored 2026-09-06): checklist 093: widget X was fixed on 2026-09-06
(venv)

- [x ] **A4. The closed entry is out of the recall pool; the successor is in it.**
      ```
      simplex memory explain "checklist 093 widget broken windows"
      ```
      Pass: `signal tokens: checklist, widget, broken, windows`; under `ADMITTED:` a line
      starting `#M kw b=1.00 cov=0.50` (your M; the `c=` value varies); `#318` (your N)
      appears NOWHERE in the output — in round 07 it was the top hit with `cov=1.00`; now
      `scope_predicate()` excludes it before scoring.
      <!-- src: memory_recall.py candidates + memory_db.py scope_predicate; explain output _verdict -->
      Expected — do not report: `pool: … candidates` is whatever your memory.db holds, and a
      SECOND admitted line for an unrelated existing entry that shares `checklist` and
      `windows` (#314 or #111 on D2) is normal — the hook admits up to two.
      Fail: any line containing `#318`, or no `#M` line under ADMITTED. Paste the block.
evidence:
$ simplex memory explain "checklist 093 widget broken windows"
pool: 134 candidates (128 with embeddings); pool-noise tokens: 26 (07, 2026, animal, anml, branch, code, d2, decision, develop, first, master, md, ...)
prompt: checklist 093 widget broken windows
signal tokens: checklist, widget, broken, windows
dropped (noise/digits/short): 093
emb=ran  floors: hits>=2 cov>=0.34 cos>=0.7 bm25>=0.35 combined>=0.45
ADMITTED:
  #328 kw b=1.00 cov=0.50 c=0.87  shared: checklist, widget
REJECTED (top 3):
  #314 none b=0.35 cov=0.50 c=0.58  shared: checklist, windows
  #111 none b=0.35 cov=0.50 c=0.55  shared: broken, windows
  #73 none b=0.00 cov=0.25 c=0.63  shared: checklist
(venv)

- [ x] **A5. A superseded entry cannot be superseded twice.**
      ```
      simplex memory write --db-only --scope global --content "checklist 093: third version" --supersedes $N; echo "exit=$?"; idof "checklist 093: third version"
      ```
      Pass: `ERROR Memory entry 318 is already superseded by #M` (your N and M), then
      `exit=1`, then `none` (nothing was written).
      <!-- src: memory_db.py supersede_entry 'already superseded'; memory_write.py results['error'] -->
      Fail: an `OK` line, `ERROR Unknown error`, `exit=0`, or a number instead of `none`. Paste it.
evidence:
$ simplex memory write --db-only --scope global --content "checklist 093: third version" --supersedes $N; echo "exit=$?"; idof "checklist 093: third version"
ERROR Memory entry 318 is already superseded by #328
exit=1
none
(venv)

- [ x] **A6. Narrowing a global entry to one project is refused, with the exit named.**
      ```
      simplex memory write --db-only --scope animal-town --content "checklist 093: narrowed copy" --supersedes $M; echo "exit=$?"
      ```
      Pass: `ERROR Refused: #M is global and the replacement is scoped to 'animal-town' —
      narrowing would hide the fact from every other project. Pass --scope global to replace
      it, or write the new entry without --supersedes.` (your M) then `exit=1`.
      <!-- src: memory_db.py supersede_entry narrowing branch -->
      Fail: an `OK` line or a different message. Paste it.
evidence:
$ simplex memory write --db-only --scope animal-town --content "checklist 093: narrowed copy" --supersedes $M; echo "exit=$?"
ERROR Refused: #328 is global and the replacement is scoped to 'animal-town' — narrowing would hide the fact from every other project. Pass --scope global to replace it, or write the new entry without --supersedes.
exit=1
(venv)

## B. Retire

- [x ] **B1. Retire the successor with a reason.**
      ```
      simplex memory retire $M --reason "checklist 093 cleanup A"
      ```
      Pass: `OK retired #M: checklist 093 cleanup A` (your M). <!-- src: memory_retire.py main -->
      Fail: `ERROR …`. Paste it.
evidence:
$ simplex memory retire $M --reason "checklist 093 cleanup A"
OK retired #328: checklist 093 cleanup A
(venv)

- [x ] **B2. The reason is on the row and the row is closed.**
      ```
      simplex memory read --id $M
      ```
      Pass: first line ends `retired]` and the context line reads
      `  context: supersedes #318; retired 2026-09-06: checklist 093 cleanup A`
      (your N; the date is the day you run this). <!-- src: memory_db.py retire_entry note -->
      Fail: `active]`, or no `retired …:` in the context line. Paste the block.
evidence:
$ simplex memory read --id $M
#328 [fact, importance 7, scope global, authored 2026-09-06, retired]
checklist 093: widget X was fixed on 2026-09-06
  context: supersedes #318; retired 2026-09-06: checklist 093 cleanup A
  supersedes #318 (authored 2026-09-06): checklist 093: widget X is broken on Windows
(venv)

- [ x] **B3. Retiring twice, or a missing id, is refused and exits 1.**
      ```
      simplex memory retire $M --reason "again"; echo "exit=$?"; simplex memory retire 999999 --reason "none"; echo "exit=$?"
      ```
      Pass: `ERROR Memory entry M is already inactive` / `exit=1`, then
      `ERROR Memory entry 999999 not found` / `exit=1`. <!-- src: memory_db.py retire_entry -->
      Fail: any `OK` line or `exit=0`. Paste the lines.
evidence:
$ simplex memory retire $M --reason "again"; echo "exit=$?"; simplex memory retire 999999 --reason "none"; echo "exit=$?"
ERROR Memory entry 328 is already inactive
exit=1
ERROR Memory entry 999999 not found
exit=1
(venv)

## C. authored_at in the digest (the round-07 C3 failure, fixed by SIMP-D2-097)

- [x ] **C1. The digest lists the control decision and not the July one.**
      ```
      simplex digest | grep "checklist 093"
      ```
      Pass: exactly one line, `- [2026-09-06] checklist 093: decided today` (#320, authored
      today). #319 is absent because Recent Decisions now fetches by the 14-day window on
      `authored_at` — in round 07 the importance-3 row was cut by a top-20-by-importance
      query before the window applied, which is why this printed nothing.
      <!-- src: session_digest.py _get_recent_decisions -> get_recent(hours=days*24, entry_type='decision') -->
      Expected — do not report: `simplex digest` prints the whole digest first; the grep
      keeps only these lines.
      Fail: a `decided in July` line, or no line at all. Paste the output.
evidence:
$ simplex digest | grep "checklist 093"
- [2026-09-06] checklist 093: decided today
Binary file (standard input) matches
(venv)

## D. Cleanup — retire every row this batch created

- [ x] **D1.**
      ```
      P=$(idof "checklist 093: decided in July, filed today"); Q=$(idof "checklist 093: decided today"); simplex memory retire $P --reason "checklist 093 cleanup"; simplex memory retire $Q --reason "checklist 093 cleanup"; simplex digest | grep -c "checklist 093"; python -c "import sqlite3;c=sqlite3.connect('database/memory/memory.db');print(c.execute(\"select count(*) from memory_entries where content like 'checklist 093:%' and is_active=1\").fetchone()[0])"
      ```
      Pass: two `OK retired #…` lines, then `0`, then `0` (#318 was closed by A1, #M by B1).
      Fail: any `ERROR`, or a count above 0 — paste the lines; a stray row can be retired by
      hand with `simplex memory retire $(idof "<its exact content>") --reason "checklist 093 cleanup"`.

---
evidence:
$ P=$(idof "checklist 093: decided in July, filed today"); Q=$(idof "checklist 093: decided today"); simplex memory retire $P --reason "checklist 093 cleanup"; simplex memory retire $Q --reason "checklist 093 cleanup"; simplex digest | grep -c "checklist 093"; python -c "import sqlite3;c=sqlite3.connect('database/memory/memory.db');print(c.execute(\"select count(*) from memory_entries where content like 'checklist 093:%' and is_active=1\").fetchone()[0])"
OK retired #319: checklist 093 cleanup
OK retired #320: checklist 093 cleanup
1
0
(venv)

## Known limits

- The recall hook's injected header `(supersedes #N — the earlier entry is retired)` is
  produced only inside a live prompt (`memory_recall.py _render`) and is covered by
  `tests/test_memory_recall.py`; `simplex memory explain` does not print that header.
- The cross-project refusal is covered by `tests/test_memory_db.py::test_supersede_scope_rules` only.
- Steps that passed in round 07 (schema v4, plain writes, `--authored`, bad-date refusal,
  `--reason` mandatory, distiller review line) are not repeated here.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `idof "<exact content>"` | Read-only bash helper (prerequisites): prints the newest memory.db id with that exact content, or `none` |
| `simplex memory write --db-only … --supersedes ID` | **Writes memory.db**: inserts the replacement and closes the old row in one transaction; a refusal writes nothing |
| `simplex memory read --id ID` | Read-only: one entry with its supersede chain and context line |
| `simplex memory explain "<prompt>"` | Read-only replay of the recall decision; runs the local embedding model (~1 s), no API spend |
| `simplex memory retire ID --reason "…"` | **Writes memory.db**: closes the entry, reason on the row |
| `simplex digest` | Read-only session digest as plain text |
| `python -c "import sqlite3; …"` | Read-only row count |

Nothing here writes anything unless a step says so.
