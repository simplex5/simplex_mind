# Memory sweep — manual tests (SIMP-D2-102, SIMP-D2-103)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `13-2026-09-06_memory-sweep-manual-tests_reviewed.md`. Tickets SIMP-D2-102 (sweep)
and SIMP-D2-103 (restore) close only on your marks.

**Verified against:** 62319ae525b9285d369b252ddf5b8b34e805bee2
**Covers:** src/utils/agent_skills/memory/memory_sweep.py, src/utils/agent_skills/memory/memory_restore.py, src/utils/agent_skills/memory/memory_db.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/doctor.py, src/simplex_cli/cli.py, scripts/setup_windows_tasks.ps1
**Branch under test:** feature/SIMP-D2-102-memory-sweep — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this round proves: the weekly sweep proposes but never retires; you approve or reject in
conversation; a wrong approval is reversible; the digest, the protocol gate and the doctor all
tell you when a proposal is waiting. Steps C2 and C5 change your real memory.db (one entry
retired and restored, one entry approved or rejected by your own judgment) — every other step
is read-only or writes only the sweep's own state file.

## Prerequisites

- [ x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ x] `git branch --show-current` prints `feature/SIMP-D2-102-memory-sweep`.
- [x ] `git pull` prints `Already up to date.` or fast-forwards to `62319ae` or later.
- [ x] The sweep has never run on this machine yet:
      ```
      ls database/memory/memory_sweep_state.json
      ```
      Pass: `ls: cannot access 'database/memory/memory_sweep_state.json': No such file or directory`.
      Fail: the file is listed — you ran the sweep before this round; delete it
      (`rm database/memory/memory_sweep_state.json`) so B1 starts clean.

---

## A. Before the first run: everything says "never ran", nothing says "broken"

- [ ] **A1. The hermetic tests pass.**
      ```
      venv/Scripts/python -m pytest tests/test_memory_sweep.py tests/test_memory_restore.py -q
      ```
      Pass: last line `16 passed` (13 sweep + 3 restore).
      Fail: any `FAILED` line — paste it.
evidence:
$ venv/Scripts/python -m pytest tests/test_memory_sweep.py tests/test_memory_restore.py -q
................                                                                                                                                                                                                                           [100%]
(venv)

- [x] **A2. Both commands are routed through the CLI.**
      ```
      simplex memory sweep --help | head -1
      simplex memory restore --help | head -1
      ```
      Pass: `usage: simplex memory sweep [-h] [--dry-run] [--review]` and
      `usage: simplex memory restore [-h] --reason REASON [--json] id`.
      <!-- src: src/simplex_cli/cli.py COMMANDS; memory_sweep.py main; memory_restore.py main -->
      Fail: `unknown command` from the CLI.
evidence1:
$ simplex memory sweep --help | head -1
usage: simplex memory sweep [-h] [--dry-run] [--review]
(venv)
evidence2:
$ simplex memory restore --help | head -1
usage: simplex memory restore [-h] --reason REASON [--json] id
(venv)

- [x ] **A3. Doctor counts the new check and reports it as never run.**
      ```
      simplex doctor | grep -E "checks|memory sweep"
      ```
      Pass: `simplex_mind doctor — 16 checks` and
      `[WARN] memory sweep: never run (expected before the first weekly cron run)`.
      <!-- src: doctor.py check_memory_sweep, LABELS -->
      Expected — do not report: the WARN is correct before B1; it becomes `[ OK ]` in B3.
evidence:
$ simplex doctor | grep -E "checks|memory sweep"
[WARN] memory sweep: never run (expected before the first weekly cron run)
       -> run memory_sweep.py manually (simplex memory sweep) or wait for cron
Binary file (standard input) matches
(venv)

- [x ] **A4. The digest is silent about the sweep before it ever ran.**
      ```
      simplex digest | grep -c "Memory Sweep"
      ```
      Pass: `0`.
      <!-- src: session_digest.py _get_sweep_status — missing state file returns [] -->
      Fail: `1` or more.

---
evidence:
$ simplex digest | grep -c "Memory Sweep"
0
(venv)

## B. The proposal: deterministic, capped, and a dry run writes nothing

- [ ] **B1. Dry run prints candidates and leaves no state file.**
      ```
      simplex memory sweep --dry-run | tail -4
      ls database/memory/memory_sweep_state.json
      ```
      Pass: the tail shows one or more `QUEUE #<id> <rule>: <reason>  [<type>, imp <n>, <date>]`
      lines, then `scanned <N> active entries: <K> queued for review, 0 already pending`, then
      `DRY RUN — nothing written.`; the `ls` still says `No such file or directory`.
      <!-- src: memory_sweep.py run() -->
      Write the scanned count here: N = ____ and the queued count: K = ____ (K is at most 20 —
      MAX_PENDING; the rest come next week).
      Expected — do not report: on this machine the first dry run showed only `closed-ticket`
      and `stale-event` candidates and no `duplicate-of` — the duplicate guard has kept the
      pool clean, so rule 2 finding nothing is correct.
evidence1:
$ simplex memory sweep --dry-run | tail -4
QUEUE #282 closed-ticket: cites DLSS-D2-001 (done 2026-08-31); reads as pending  [event, imp 7, 2026-08-31]
QUEUE #294 closed-ticket: cites FPT-D2-031 (done 2026-09-04), FPT-D2-036 (done 2026-09-04); reads as pending  [event, imp 6, 2026-09-04]
scanned 291 active entries: 20 queued for review, 0 already pending
DRY RUN ▒ nothing written.
(venv)
evidence2:
$ ls database/memory/memory_sweep_state.json
ls: cannot access 'database/memory/memory_sweep_state.json': No such file or directory
(venv)

- [ x] **B2. The real run queues the same candidates and writes the state file.**
      ```
      simplex memory sweep | tail -1
      ls database/memory/memory_sweep_state.json
      tail -2 logs/memory_sweep.log
      ```
      Pass: the tail line matches B1's summary line exactly (same N and K); the state file is
      listed; the journal's last lines are `[<UTC timestamp>] QUEUE #<id> <rule>: <reason>`.
      <!-- src: memory_sweep.py run(), journal() -->
      Fail: different counts between B1 and B2 (the rules are deterministic — that would be a bug).
evidence1:
$ simplex memory sweep | tail -1
scanned 291 active entries: 20 queued for review, 0 already pending
(venv)
evidence2:
$ ls database/memory/memory_sweep_state.json
database/memory/memory_sweep_state.json
(venv)
evidence3:
$ tail -2 logs/memory_sweep.log
[2026-09-07T00:12:50.506646+00:00] QUEUE #282 closed-ticket: cites DLSS-D2-001 (done 2026-08-31); reads as pending
[2026-09-07T00:12:50.506646+00:00] QUEUE #294 closed-ticket: cites FPT-D2-031 (done 2026-09-04), FPT-D2-036 (done 2026-09-04); reads as pending
(venv)


- [ ] **B3. Doctor, digest and the protocol gate all surface the queue.**
      ```
      simplex doctor | grep "memory sweep"
      simplex digest | grep -A2 "## Memory Sweep"
      ```
      Pass: `[ OK ] memory sweep: last run 2026-09-<dd>, <K> retire candidates pending review`;
      the digest block reads `## Memory Sweep`, `Memory sweep last run: 2026-09-<dd> — scanned …`,
      `PENDING RETIRE CANDIDATES: <K> — propose them to the user by rule (simplex memory sweep --review, …`.
      <!-- src: doctor.py check_memory_sweep; session_digest.py _get_sweep_status -->
      Then, in a Claude session started AFTER B2, send any prompt (e.g. `question: hi`):
      Pass: the terminal shows a `[protocol-gate: sweep]` marker on that prompt and the session
      offers to walk you through the candidates. Send a second prompt: no marker (once per session).
      <!-- src: protocol_gate.py check_sweep, main() systemMessage -->
evidence1:
$ simplex doctor | grep "memory sweep"
[ OK ] memory sweep: last run 2026-09-07, 20 retire candidates pending review
(venv)
evidence2:
$ simplex digest | grep -A2 "## Memory Sweep"
## Memory Sweep
Binary file (standard input) matches
(venv)

- [x ] **B4. Review groups the queue by rule with one reason line each.**
      ```
      simplex memory sweep --review | head -8
      ```
      Pass: `<K> pending retire candidate(s):`, then `  <rule> (<count>):`, then per entry
      `    #<id>  [<type>, imp <n>, <date>, <scope>]  <reason>` and a quoted snippet line.
      The last line of the full output is
      `Resolve with --approve <id|all> [...] and/or --reject <id|all> [...]; simplex memory restore <id> --reason ... reverses an approval.`
      <!-- src: memory_sweep.py review() -->
      Fail: an entry without a reason, or a `preference` type anywhere in the list (never proposed).
evidence:
$ simplex memory sweep --review | head -8
20 pending retire candidate(s):
  closed-ticket (20):
    #17  [event, imp 6, 2026-07-19, global]  cites ANML-D2-044 (done 2026-07-19); reads as pending
         "Session progress 2026-07-19 (animal-town, 5 tickets done): ANML-D2-044 build-mode fly-cam (B▒"
    #72  [decision, imp 8, 2026-07-26, global]  cites ANML-D2-273 (done 2026-07-26); reads as pending
         "PROJECT_ANIMAL_TOWN process, USER REQUEST 2026-07-26 (ANML-D2-273): manual-test review rounds now▒"
    #76  [decision, imp 9, 2026-07-26, global]  cites SIMP-D2-017 (done 2026-07-26); reads as pending
         "DECISION 2026-07-26 (SIMP-D2-017): protocol enforcement in simplex_mind is now hook-shaped -▒"
(venv)

- [ x] **B5. A second run does not re-queue what is already pending.**
      ```
      simplex memory sweep | tail -1
      ```
      Pass: `scanned <N> active entries: <J> queued for review, <K> already pending` where J is 0
      when B1 queued fewer than 20, otherwise J fills the queue up to 20 with NEW ids only.
      <!-- src: memory_sweep.py mine_candidates — pending ids skipped, cap = MAX_PENDING - pending -->
      Fail: an id that was in B4's list printed again as `QUEUE #<id>`.

---
evidence:
$ simplex memory sweep | tail -1
scanned 291 active entries: 0 queued for review, 20 already pending
(venv)

## C. Approve, restore, reject — and every refusal leaves the database alone

- [x ] **C1. Bad ids are refused before anything mutates.**
      ```
      simplex memory sweep --approve 999999; echo "exit=$?"
      simplex memory sweep --approve abc; echo "exit=$?"
      ```
      Pass: `ERROR: not in pending queue: #999999` then `Nothing applied — fix the id list and rerun.`
      and `exit=1`; the second prints `ERROR: not an id: abc`, `Nothing applied …`, `exit=1`.
      <!-- src: memory_sweep.py _parse_ids, resolve_many -->
evidence1:
$ simplex memory sweep --approve 999999; echo "exit=$?"
ERROR: not in pending queue: #999999
Nothing applied — fix the id list and rerun.
exit=1
(venv)
evidence2:
$ simplex memory sweep --approve abc; echo "exit=$?"
ERROR: not an id: abc
Nothing applied — fix the id list and rerun.
exit=1
(venv)

- [ x] **C2. Approving one candidate retires it softly, with the rule in the reason.**
      Pick the first id in the review list and capture it:
      ```
      N=$(simplex memory sweep --review | sed -n 's/^    #\([0-9]*\).*/\1/p' | head -1); echo "N=$N"
      simplex memory sweep --approve $N
      simplex memory read --id $N | head -3
      ```
      Write N here: _17___
      Pass: `APPROVE #<N> <rule>: <reason>`; the read shows the header
      `#<N> [<type>, importance <n>, scope <scope>, authored <date>, retired]` and, on the context
      line, `retired 2026-09-<dd>: <rule>: <reason> (weekly sweep, approved 2026-09-<dd>)`.
      <!-- src: memory_sweep.py resolve_many; memory_db.retire_entry; memory_read.py describe_entry ('retired') -->
      Fail: the header still says `active`, or the read prints `not found` (retire never deletes).
evidence1:
$ N=$(simplex memory sweep --review | sed -n 's/^    #\([0-9]*\).*/\1/p' | head -1); echo "N=$N"
N=17
(venv)
evidence2:
$ simplex memory sweep --approve $N
APPROVE #17 closed-ticket: cites ANML-D2-044 (done 2026-07-19); reads as pending
(venv)
evidence3:
$ simplex memory read --id $N | head -3
#17 [event, importance 6, scope global, authored 2026-07-19, retired]
Session progress 2026-07-19 (animal-town, 5 tickets done): ANML-D2-044 build-mode fly-cam (B toggle, GameModeController first mode concept), 045 Enhanced Hierarchy Unity 6 texture fix, 046 far-clip 11mm culling bug from partial MCP Lens set (lens now copied from live camera), 047 terrain clamp + 120m height cap, 048 structure placement system (BuildableDefinition catalog, grid-snap ghost, wood costs) - P1 building pillar now exists end-to-end: gather wood -> build Hut/Crate/Fence. G6.1 complete in goal.md. Playtest loop with user-reviewed checklists (_reviewd files) working well. Open: MapMagic/Plugins imports uncommitted, push to origin pending session end.
  context: retired 2026-09-07: closed-ticket: cites ANML-D2-044 (done 2026-07-19); reads as pending (weekly sweep, approved 2026-09-07)
(venv)


- [x] **C3. The retired entry no longer reaches recall or search.**
      ```
      simplex memory search --query "$(simplex memory read --id $N | sed -n 2p | cut -c1-60)" | grep -cE "\"id\": $N(,|$)"
      ```
      Pass: `0` — the search is fed the entry's own first 60 characters and its JSON result
      block (`"id": <n>,` per hit) still does not contain N.
      <!-- src: memory_db.scope_predicate — is_active = 1 filters every read path; hybrid_search.py prints the JSON result -->
      Expected — do not report: the first line `OK Found <n> results using hybrid search` is
      other entries matching those words; only N's absence matters.
      Expected — do not report: `simplex memory read --id $N` (C2) still shows it in full;
      only the automatic paths (recall hook, search, digest) hide retired rows.
evidence:
$ simplex memory search --query "$(simplex memory read --id $N | sed -n 2p | cut -c1-60)" | grep -cE "\"id\": $N(,|$)"
0
(venv)

- [x ] **C4. Restore reverses the retirement and is refused when there is nothing to reverse.**
      ```
      simplex memory restore $N --reason "checklist round 13"
      simplex memory read --id $N | head -1
      simplex memory restore $N --reason "again"; echo "exit=$?"
      ```
      Pass: `OK restored #<N>: checklist round 13`; the header now ends with `active]`; the
      second restore prints `ERROR Memory entry <N> is already active` and `exit=1`.
      <!-- src: memory_restore.py main; memory_db.restore_entry -->
      Expected — do not report: N is NOT back in the pending queue (`--review` no longer lists
      it) — an approved id leaves the queue; the next weekly run may propose it again, and
      that is the intended place to decide on it.
evidence1:
$ simplex memory restore $N --reason "checklist round 13"
OK restored #17: checklist round 13
(venv)
evidence2:
$ simplex memory read --id $N | head -1
#17 [event, importance 6, scope global, authored 2026-07-19, active]
(venv)
evidence3:
$ simplex memory restore $N --reason "again"; echo "exit=$?"
ERROR Memory entry 17 is already active
exit=1
(venv)

- [ ] **C5. Reject (or approve) the next candidate by your own judgment; the pair is remembered.**
      Read the next entry and decide as you would in a real review:
      ```
      M=$(simplex memory sweep --review | sed -n 's/^    #\([0-9]*\).*/\1/p' | head -1); echo "M=$M"
      simplex memory read --id $M
      ```
      Write M here: _72___ and your call: approve / reject.
      If you would NOT retire it: `simplex memory sweep --reject $M` — Pass: `REJECT #<M> <rule>: <reason>`.
      If you WOULD retire it: `simplex memory sweep --approve $M` — Pass: `APPROVE #<M> …` and
      the entry is retired as in C2 (leave it retired; that is a real decision).
      Then:
      ```
      simplex memory sweep --dry-run | grep -c "QUEUE #$M "
      ```
      Pass: `0` — a rejected (id, rule) pair is never proposed by that rule again, and an
      approved id is inactive and out of the pool.
      <!-- src: memory_sweep.py mine_candidates — rejected pairs skipped; load_pool is_active = 1 -->
evidence1:
$ M=$(simplex memory sweep --review | sed -n 's/^    #\([0-9]*\).*/\1/p' | head -1); echo "M=$M"
M=72
(venv)
evidence2:
$ simplex memory read --id $M
#72 [decision, importance 8, scope global, authored 2026-07-26, active]
PROJECT_ANIMAL_TOWN process, USER REQUEST 2026-07-26 (ANML-D2-273): manual-test review rounds now produce a MASTER TESTING REPORT at testing/MASTER_TESTING_REPORT.md. Their ask: "i think what i would like is master testing report based on my
reviews so i can see clearly what tickets are associated with what i reviewed and i can ask you to work on them ... going forward any reviewed reports add into this after you've created tickets and reviewed my reviews." FIXED ORDER PER ROUND,
 now written into PROJECT_ANIMAL_TOWN/CLAUDE.md.ref: (1) create tickets from the user's annotations FIRST, (2) append the round to the report so every line carries a real ticket ID, (3) move both files (checklist + _reviewed copy) into testin
g/<date>/completed/ so the top level of a date folder is always the queue of what still needs testing. The completed/ convention was the user's own move, adopted after observing it in git status. The report carries: a READY TO WORK queue orde
red by what unblocks the most, a BLOCKED table naming each blocker, an AWAITING REVIEW list, per-round detail of what passed versus what could not be tested, and the decisions the user made during each round. WHY IT EXISTS: one overnight sess
ion committed work for 27 tickets across 9 unrelated areas and generated 9 checklists, after which the mapping from "what I tested and complained about" to "the ticket you can tell me to work on" lived only in chat scrollback.
(venv)
evidence3:
$ simplex memory sweep --dry-run | grep -c "QUEUE #$M "
0
(venv)

- [ x] **C6. Naming an id in both lists refuses the whole call.**
      ```
      K2=$(simplex memory sweep --review | sed -n 's/^    #\([0-9]*\).*/\1/p' | head -1); echo "K2=$K2"
      simplex memory sweep --approve $K2 --reject $K2; echo "exit=$?"
      simplex memory sweep --review | grep -c "#$K2 "
      ```
      Pass: `ERROR: named in both --approve and --reject: #<K2>`, `Nothing applied …`, `exit=1`,
      and the review still lists it (`1`).
      <!-- src: memory_sweep.py resolve_many — validation before any mutation -->

---
evidence1:
$ K2=$(simplex memory sweep --review | sed -n 's/^    #\([0-9]*\).*/\1/p' | head -1); echo "K2=$K2"
K2=72
(venv)
evidence2:
$ simplex memory sweep --approve $K2 --reject $K2; echo "exit=$?"
ERROR: named in both --approve and --reject: #72
Nothing applied — fix the id list and rerun.
exit=1
(venv)
evidence3:
$ simplex memory sweep --review | grep -c "#$K2 "
1
(venv)

## D. The weekly job is registered

- [ x] **D1. Task Scheduler carries the third task.** (PowerShell, not Git Bash; re-registers
      the other two tasks idempotently — no spend, no run.)
      ```
      powershell -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1
      powershell -Command "Get-ScheduledTask SimplexMind-MemorySweep | Select-Object TaskName,State"
      ```
      Pass: the script prints `registered SimplexMind-MemorySweep (Sun 04:30)` as its last line
      and the query shows a `SimplexMind-MemorySweep` row with state `Ready`.
      <!-- src: scripts/setup_windows_tasks.ps1 -->
      Fail: `venv interpreter not found` (create the venv first) or no row.

---
evidence1:
$ powershell -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1
registered SimplexMind-Ingest (every 5 min)
registered SimplexMind-Autotune (Sun 04:00)
registered SimplexMind-MemorySweep (Sun 04:30)
(venv)
evidence2:
$ powershell -Command "Get-ScheduledTask SimplexMind-MemorySweep | Select-Object TaskName,State"

TaskName                State
--------                -----
SimplexMind-MemorySweep Ready


(venv)

## Known limits

- The `closed-ticket` rule only sees full ticket ids (`SIMP-D2-058`); shorthand like
  "058 still open" in the same entry is not parsed, so an entry can be proposed while one of
  its shorthand tickets is still open — that is what the review conversation is for.
- No "never recalled in 90 days" rule yet: recall logging is weeks old (SIMP-D2-072); revisit
  once `memory_access_log` carries 90 days.
- The rule needs every cited ticket's prefix to resolve through this machine's projects.yaml;
  a prefix from an unregistered project counts as "not closed" and suppresses the proposal.
- This round does not wait for the Sunday 04:30 run; D1 proves registration, B2 proves the
  script the task will execute. The first scheduled run shows up as a `Memory sweep last run:`
  line in the digest the following week.
- Rule 2 (`duplicate-of`) is exercised only by the hermetic tests in A1 — the live pool had no
  pair above the 0.85 coverage bar on 2026-09-06.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/Scripts/python -m pytest tests/test_memory_sweep.py tests/test_memory_restore.py -q` | Hermetic tests on a temp DB; touches nothing real |
| `simplex memory sweep --dry-run` | Prints the proposal, writes nothing |
| `simplex memory sweep` | Mines into `database/memory/memory_sweep_state.json` + `logs/memory_sweep.log`; retires nothing |
| `simplex memory sweep --review` | Lists the queue grouped by rule |
| `simplex memory sweep --approve <id\|all>` | Retires those entries softly (row kept, `is_active = 0`) — the only step that changes memory.db |
| `simplex memory sweep --reject <id\|all>` | Records the (id, rule) pair; never proposed by that rule again |
| `simplex memory restore <id> --reason "..."` | Reverses a retirement |
| `simplex memory read --id <id>` | Shows one entry in full, active or retired |
| `simplex memory search --query "..."` | Hybrid search over active entries only |
| `simplex doctor` / `simplex digest` | Read-only health page / session digest |
| `powershell -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1` | Registers the three Task Scheduler tasks (idempotent) |

Nothing here spends model tokens. Steps C2, C4 and C5 write to memory.db as described; every other step is read-only or touches only the sweep's state file and journal.
