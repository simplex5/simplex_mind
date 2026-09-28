# Memory recall tuning: stale progress notes and harness prompts

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-09-27_memory-recall-tuning-manual-tests_reviewed.md`. Ticket SIMP-D2-133 closes only on your marks.

**Verified against:** a6673f17a493b601ec1b0e5322bbbbdd20099cd1
**Covers:** src/utils/agent_skills/memory/memory_recall.py, src/utils/agent_skills/memory/hook_state.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).
`animal-town` does NOT carry this change — run every step with simplex_mind on `develop`.

What changed: the memory-recall hook (the `[memory-recall: #…]` line you see on some prompts)
no longer picks **session-progress notes older than 14 days** — the "overnight session shipped
9 tickets…" entries that matched almost any prompt. Fresh progress notes (last 14 days) still
qualify, so "continue where we left off" prompts keep their checkpoint. It also ignores the
**"Your claude.ai usage limit has reset…"** message the harness sends on its own.

Every step runs in Git Bash. Sections A and B only read; step C1 writes one log row to
`database/hooks.db`, nothing else.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/python.exe ...` instead of `! python ...`.
- [ x] `git branch --show-current` prints `develop`.
- [x ] `git pull` prints `Already up to date.` or fast-forwards to `a6673f1` or later.

---

## A. Tests

- [x ] **A1. The recall test file passes, including the four new SIMP-D2-133 tests.**
      ```
      python -m pytest tests/test_memory_recall.py
      ```
      Pass: the last line starts with `28 passed in`.
      Fail: any `failed`, or `24 passed` (the new tests are missing — wrong branch or not pulled).

## B. Old progress notes are out of the pool (read-only)

- [ x] **B1. No progress note older than 14 days is left in the pool the hook picks from, while memory.db still holds them.**
      ```
      python -c "import sys; sys.path[:0]=['src/utils/agent_skills','src/utils/agent_skills/memory']; import memory_recall as m, sqlite3; from datetime import datetime, timedelta, timezone; cut=(datetime.now(timezone.utc)-timedelta(days=m.EVENT_MAX_AGE_DAYS)).strftime('%Y-%m-%d %H:%M:%S'); pool=m.candidates(set()); sp=[e['id'] for e in pool if e['type']=='event' and m._decided_at(e)<cut]; n=sqlite3.connect('database/memory/memory.db').execute(\"select count(*) from memory_entries where is_active=1 and importance>=6 and type='event' and scope='global' and coalesce(authored_at,created_at)<?\",(cut,)).fetchone()[0]; print(f'stale events in recall pool: {len(sp)} | stale global events in memory.db: {n}')"
      ```
      Pass: `stale events in recall pool: 0 | stale global events in memory.db: 18` — the second number may be higher if more notes age out; it must be above 0 and the first must be 0. <!-- src: memory_recall.py candidates (EVENT_MAX_AGE_DAYS filter) -->
      Fail: the first number is above 0 (before this change it equals the second one, 18).
      Expected, not a bug: the notes are still in memory.db and still searchable (`simplex memory search`); only the automatic recall skips them.

- [ x] **B2. The prompt that opened last night's maintenance session no longer pulls the July "review marathon" note (#37).**
      ```
      python src/utils/agent_skills/memory/memory_recall.py --explain "switch to simplex_mind develop i want to do some maintenance" | grep -c "#37 "
      ```
      Pass: `0`. <!-- src: memory_recall.py explain -->
      Fail: `1` or more. On 2026-09-27 the old code injected #37 (an event from 2026-07-19) for this exact prompt.

- [x ] **B3. Guard, true before and after: a prompt with a real match still recalls it.**
      ```
      python src/utils/agent_skills/memory/memory_recall.py --explain "why do the simplex_mind tests leave git fsmonitor daemons running on this machine" | sed -n '/ADMITTED/,/REJECTED/p'
      ```
      Pass: the first line under `ADMITTED:` starts with `#489 kw` (the fsmonitor fix note). <!-- src: memory_recall.py explain / _verdict -->
      Fail: `(none)` under `ADMITTED:` — the tuning cut too deep.
      This step does not prove the change; it proves the change did not break recall.
      evidence: $ python src/utils/agent_skills/memory/memory_recall.py --explain "why do the simplex_mind tests leave git fsmonitor daemons running on this machine" | sed -n '/ADMITTED/,/REJECTED/p'
ADMITTED:
  #489 kw b=1.00 cov=0.71 c=0.81  shared: daemons, fsmonitor, git, machine, tests
  #84 emb b=0.27 cov=0.43 c=0.77  shared: git, machine, tests
REJECTED (top 3):
(venv)

## C. Harness-sent prompt is skipped (writes one hooks.db log row)

- [x ] **C1. The usage-limit-reset notice is skipped, fed to the hook exactly the way Claude Code feeds it, and the log says why.**
      ```
      SID=chk-c1-$(date +%s); echo "{\"prompt\": \"Your claude.ai usage limit has reset. Continue the task you were working on when the limit was reached; do not repeat work that is already complete.\", \"session_id\": \"$SID\"}" | py src/utils/agent_skills/memory/memory_recall.py; python -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); print(*c.execute('select outcome, reason from hook_events where hook=? and session_id=?', ('memory_recall', sys.argv[1])).fetchone())" "$SID"
      ```
      Pass: exactly one line: `skipped harness-prompt`. <!-- src: memory_recall.py main() _done("skipped", "harness-prompt") -->
      Fail: a `{"systemMessage": "[memory-recall: …` line (it fired), `skipped no-match …` (the old code: it reached matching), or `TypeError: … NoneType` (the hook never logged — it did not run).

---

## Known limits

- The 14-day cutoff for fresh progress notes is covered by the automated tests only
  (`test_recent_event_entries_are_still_recalled`); on `develop` no brain-level progress
  note is newer than 2026-09-07, so there is nothing live to show.
- `animal-town` does not carry this change until the held merge happens; Animal Town
  sessions keep the old behaviour until then.
- The subconscious hook still reacts to the usage-limit notice; only memory recall was
  tuned (it can adopt `hook_state.is_harness_prompt` later).
- Relevance is judged by you in daily use; no step here measures "was the recalled memory useful".

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts the venv's `python` first on PATH for this terminal window |
| `python -m pytest tests/test_memory_recall.py` | Runs the recall hook's tests (no model calls, no writes to live DBs) |
| `python src/utils/agent_skills/memory/memory_recall.py --explain "…"` | Replays the recall decision for a prompt, read-only; same as `simplex memory explain "…"` |
| `echo '{…}' \| py src/utils/agent_skills/memory/memory_recall.py` | Runs the hook itself the way Claude Code does (`py` launcher); logs one hooks.db row |

Nothing here writes anything unless a step says so. No model calls, no pushes.
