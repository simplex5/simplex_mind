# Sweep review refresh + ticket-gate parked tickets — manual tests (SIMP-D2-106, SIMP-D2-099)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `15-2026-09-06_sweep-review-refresh-manual-tests_reviewed.md`. Tickets SIMP-D2-106
and SIMP-D2-099 close only on your marks.

**Verified against:** ba58851923453c3c2d89a0f92c6304c02f1fd8c0
**Covers:** src/utils/agent_skills/memory/memory_sweep.py, src/utils/agent_skills/tickets/pretooluse_gate.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this round proves: (1) `simplex memory sweep --review` and `--approve/--reject` drop a
candidate that was superseded or retired by hand since the weekly run, persist the drop, and
report a named dropped id as `GONE` instead of an error (SIMP-D2-106); (2) a ticket parked at
`pending_user_verification` and touched this session satisfies the ticket-gate, so
review-round work no longer trips the `[ticket-gate: …]` nag (SIMP-D2-099).

The live ghost (#272, superseded by #335) was already dropped when the fix was smoke-tested,
so section B rebuilds the situation with a throwaway entry and cleans it up at the end.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`. Sections A
      and B run in a plain Git Bash window; section C runs INSIDE a Claude Code session.
- [x ] `git branch --show-current` prints `develop`.
- [x ] `git pull` prints `Already up to date.` or fast-forwards to `ba58851` or later.

---

## A. Tests

- [x ] **A1. The two hermetic test files pass.**
      ```
      venv/Scripts/python -m pytest tests/test_memory_sweep.py tests/test_pretooluse_gate.py
      ```
      Pass: last line `32 passed in …` (no `F` in the dots, no `FAILED` line). Paste the last line.
      <!-- src: tests/test_memory_sweep.py (17 tests), tests/test_pretooluse_gate.py (15 tests); pyproject addopts -q already set, do not add -q -->
      Fail: any `FAILED tests/…` line.

---
evidence:
$ venv/Scripts/python -m pytest tests/test_memory_sweep.py tests/test_pretooluse_gate.py
................................                                                                                                                                                                                                           [100%]
32 passed in 2.39s
(venv)

## B. Sweep review drops an inactive candidate (SIMP-D2-106)

- [x ] **B1. Plant a throwaway entry that the closed-ticket rule will propose.**
      ```
      M=$(simplex memory write --type event --importance 3 --scope global --content "ROUND15 THROWAWAY: merge pending for the widget batch (SIMP-D2-104), awaiting the review round" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "M=$M"
      ```
      Pass: `M=<a number>`. Write M here: ____
      <!-- src: memory_db.add_entry message "Memory entry created with ID {entry_id}"; _common.cli_finish prefixes "OK " -->
      Fail: `M=` empty — paste the full output of the write command (a near-duplicate refusal
      prints `ERROR …`; re-run with a different word in place of "widget").
      Where the value comes from: the id in the `OK Memory entry created with ID N` line.
evidence:
$ M=$(simplex memory write --type event --importance 3 --scope global --content "ROUND15 THROWAWAY: merge pending for the widget batch (SIMP-D2-104), awaiting the review round" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "M=$M"
M=337
(venv)

- [ x] **B2. Queue it. This is the weekly job run by hand and it will ALSO queue the real
      candidates the next cron would have proposed.**
      ```
      simplex memory sweep | tail -1
      simplex memory sweep --review | grep -c "#$M "
      ```
      Pass: first command prints `scanned <n> active entries: <k> queued for review, 0 already pending`
      with k ≥ 1; second command prints `1`.
      <!-- src: memory_sweep.py run() summary line; review() prints "    #<id>  [type, imp …" per candidate -->
      Expected — do not report: k is around 13, not 1 — the dry run on 2026-09-06 showed 12
      real candidates waiting for Sunday's cron; you have just brought that proposal forward.
      Leave them pending; the next Claude session walks you through them by rule.
      Fail: second command prints `0` — the throwaway was not proposed; paste the `--review` output.
evidence1:
$ simplex memory sweep | tail -1
scanned 283 active entries: 14 queued for review, 0 already pending
(venv)
evidence2:
$ simplex memory sweep --review | grep -c "#$M "
1
(venv)

- [x] **B3. Supersede it by hand — the situation that produced the bug.**
      ```
      S=$(simplex memory write --type event --importance 3 --scope global --supersedes $M --content "ROUND15 THROWAWAY: widget batch merged on 2026-09-06 (SIMP-D2-104)" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "S=$S"
      ```
      Pass: `S=<a number>`, and it is a different number from M. Write S here: ____
      <!-- src: memory_db.supersede_entry message "Memory entry created with ID {new_id}, superseding #{old_id}" -->
      Fail: `S=` empty — paste the output.
evidence: 
$ S=$(simplex memory write --type event --importance 3 --scope global --supersedes $M --content "ROUND15 THROWAWAY: widget batch merged on 2026-09-06 (SIMP-D2-104)" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "S=$S"
S=338
(venv)

- [ x] **B4. `--review` drops the ghost and says so (the round-13 defect).** Before the fix
      this listed `#M` as still pending.
      ```
      simplex memory sweep --review | head -1
      simplex memory sweep --review | grep -c "#$M "
      ```
      Pass: first command prints `DROPPED 1 pending candidate(s) already inactive`; second prints `0`.
      <!-- src: memory_sweep.py review() -> refresh_pending() + save_state(); DROPPED line -->
      Expected — do not report: the first command's DROPPED line appears only on the first
      `--review` after the supersede; the second command (a second `--review`) starts straight
      at `<k-1> pending retire candidate(s):` because the drop was persisted. Both are correct.
      Fail: first line is `<k> pending retire candidate(s):` and the count is `1` — the ghost is
      still listed.
evidence1:
$ simplex memory sweep --review | head -1
DROPPED 1 pending candidate(s) already inactive
(venv)
evidence2:
$ simplex memory sweep --review | grep -c "#$M "
0
(venv)

- [ x] **B5. Naming the dropped id is not an error.** Plant and supersede a second throwaway
      without running `--review` in between, then approve it by id:
      ```
      M2=$(simplex memory write --type event --importance 3 --scope global --content "ROUND15 THROWAWAY: gadget rollout still awaiting sign-off (SIMP-D2-104)" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "M2=$M2"
      simplex memory sweep | tail -1
      S2=$(simplex memory write --type event --importance 3 --scope global --supersedes $M2 --content "ROUND15 THROWAWAY: gadget rollout signed off on 2026-09-06 (SIMP-D2-104)" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "S2=$S2"
      simplex memory sweep --approve $M2; echo "exit=$?"
      ```
      Pass: the approve prints `GONE #<M2> already inactive (superseded or retired by hand) — dropped from the queue`
      and `exit=0`. Write M2 here: ____ S2 here: ____
      <!-- src: memory_sweep.py resolve_many() GONE line -->
      Expected — do not report: the `simplex memory sweep` line in the middle prints
      `… 1 queued for review, <k-1> already pending` — only the new throwaway is new.
      Fail: `SKIP #<M2> …` (the old behaviour) or `ERROR: not in pending queue: #<M2>` followed
      by `Nothing applied` and `exit=1`.
evidence1:
$ M2=$(simplex memory write --type event --importance 3 --scope global --content "ROUND15 THROWAWAY: gadget rollout still awaiting sign-off (SIMP-D2-104)" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "M2=$M2"
M2=339
(venv)
evidence2:
$ simplex memory sweep | tail -1
scanned 284 active entries: 1 queued for review, 13 already pending
(venv)
evidence3:
$ S2=$(simplex memory write --type event --importance 3 --scope global --supersedes $M2 --content "ROUND15 THROWAWAY: gadget rollout signed off on 2026-09-06 (SIMP-D2-104)" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "S2=$S2"
S2=340
(venv)
evidence4:
$ simplex memory sweep --approve $M2; echo "exit=$?"
GONE #339 already inactive (superseded or retired by hand) — dropped from the queue
exit=0
(venv)

- [x ] **B6. A never-queued id is still an error (the SIMP-D2-067 contract holds).**
      ```
      simplex memory sweep --approve 999999; echo "exit=$?"
      ```
      Pass: `ERROR: not in pending queue: #999999`, then `Nothing applied — fix the id list and rerun.`, then `exit=1`.
      <!-- src: memory_sweep.py resolve_many() validation pass -->
evidence:
$ simplex memory sweep --approve 999999; echo "exit=$?"
ERROR: not in pending queue: #999999
Nothing applied — fix the id list and rerun.
exit=1
(venv)

- [ ] **B7. Clean up: retire the two successor throwaways so they never surface in recall.**
      ```
      simplex memory retire $S --reason "round 15 throwaway"
      simplex memory retire $S2 --reason "round 15 throwaway"
      simplex memory search --query "ROUND15 THROWAWAY" | grep -c "ROUND15"
      ```
      Pass: `OK retired #<S>: round 15 throwaway`, `OK retired #<S2>: round 15 throwaway`, then `0`.
      <!-- src: memory_retire.py main "OK retired #{id}: {reason}"; retired rows are hidden from every read path -->
      Expected — do not report: M and M2 need no cleanup — superseding already closed them.
      Fail: the grep prints a number above `0` — paste the search output.

---
evidence1:
$ simplex memory retire $S --reason "round 15 throwaway"
OK retired #338: round 15 throwaway
(venv)
evidence2:
$ simplex memory retire $S2 --reason "round 15 throwaway"
OK retired #340: round 15 throwaway
(venv)
evidence3:
$ simplex memory search --query "ROUND15 THROWAWAY" | grep -c "ROUND15"
1
(venv)

## C. Ticket-gate accepts a parked ticket touched this session (SIMP-D2-099)

Run this section INSIDE a fresh Claude Code session started in `H:/projects/simplex_mind` on
`develop` (a fresh session so no other ticket has been touched in it). SIMP-D2-106 and
SIMP-D2-099 are both parked at `pending_user_verification` while you run this round — that is
the precondition the fix is about.

- [x ] **C1. Touch the parked ticket, then make the session write a file.** In the Claude
      prompt, run the touch yourself first:
      ```
      ! venv/Scripts/simplex.exe ticket update --id SIMP-D2-099 --note "round 15 C1 touch"
      ```
      Pass: `OK SIMP-D2-099 updated`.
      <!-- src: ticket_update.py "OK {id} updated" -->
      Then type this to Claude, exactly:
      `question: write the single line "round 15" to testing/2026-09-06/round15_scratch.txt using the Write tool, then stop. Do not create a ticket.`
      Pass: the file is written and NO line starting `[ticket-gate:` appears in the terminal.
      Before the fix, the marker `[ticket-gate: no ticket created or touched this session — demanded one before this edit]` fired here.
      <!-- src: pretooluse_gate._has_session_ticket status IN ('open','in_progress','pending_user_verification') -->
      Fail: that marker appears — paste it.
evidence:
$ ! venv/Scripts/simplex.exe ticket update --id SIMP-D2-099 --note "round 15 C1 touch"
OK SIMP-D2-099 updated
{
  "success": true,
  "ticket": {
    "id": "SIMP-D2-099",
    "ticket_type": "improvement",
    "status": "pending_user_verification",
    "priority": "low",
    "title": "ticket-gate ignores tickets parked at pending_user_verification that were touched this session",
    "description": "Observed 2026-09-06 while writing round-10 checklist for SIMP-D2-093 (status pending_user_verification, note added minutes earlier) plus 094-098 all touched this session: pretooluse_gate fired '[ticket-gate: no ticket crea
ted or touched this session]' on a Write. The gate counts only open/in_progress rows; review-round work (re-issued checklists, notes) legitimately happens under a pending_user_verification ticket. Include pending_user_verification in the touc
hed-this-session query.",
    "project": "global",
    "how_discovered": "manually logged",
    "created_at": "2026-09-06 22:20:33",
    "updated_at": "2026-09-07 01:01:13",
    "resolved_at": null,
    "notes": "[2026-09-07 00:47:18] Bundled into SIMP-D2-106's round-15 checklist by user decision 2026-09-06\n\n[2026-09-07 00:51:27] Round 15 checklist shared with SIMP-D2-106\n\n[2026-09-07 00:53:38] Fix committed 1a96e5f; verified live in
 round 15 section C\n\n[2026-09-07 01:01:13] round 15 C1 touch",
    "origin": null,
    "split_from": null,
    "user_facing": 1,
    "checklist": "testing/2026-09-06/15-2026-09-06_sweep-review-refresh-manual-tests.md"
  },
  "id": "SIMP-D2-099"
}
(venv)

- [x ] **C2. The hook logged the skip, not a fire.** Still in the Claude prompt:
      ```
      ! venv/Scripts/python.exe -c "import sqlite3;c=sqlite3.connect('database/hooks.db');print(c.execute(\"select outcome,reason from hook_events where hook='ticket_gate' order by id desc limit 1\").fetchone())"
      ```
      Pass: `('skipped', 'session-ticket-exists')`.
      <!-- src: pretooluse_gate.main _done("skipped", "session-ticket-exists"); hook_state.log_event -->
      Fail: `('fired', 'no-session-ticket')`.
      Expected — do not report: if the Write in C1 landed outside the repo the row reads
      `('skipped', 'outside-managed-paths')` — that means the file path was wrong, redo C1
      with the path as given.
evidence:
$ ! venv/Scripts/python.exe -c "import sqlite3;c=sqlite3.connect('database/hooks.db');print(c.execute(\"select outcome,reason from hook_events where hook='ticket_gate' order by id desc limit 1\").fetchone())"
('skipped', 'session-ticket-exists')
(venv)

- [ ] **C3. Clean up the scratch file.**
      ```
      ! rm testing/2026-09-06/round15_scratch.txt; echo "exit=$?"
      ```
      Pass: `exit=0`.

---
evidence:
$ ! rm testing/2026-09-06/round15_scratch.txt; echo "exit=$?"
rm: cannot remove 'testing/2026-09-06/round15_scratch.txt': No such file or directory
exit=0
(venv)

## Known limits

- The race where an entry goes inactive between the queue refresh and `retire_entry` (the
  `SKIP` path) is covered by a unit test only, not reproduced live.
- SIMP-D2-105 (protocol prose in CLAUDE.md / AGENTS.md) is not verified by this round.
- The ticket-gate check in section C is only meaningful while no `open`/`in_progress` ticket
  has been touched in that Claude session — a fresh session is the control.
- B2 brings Sunday's retire proposal forward; the walkthrough of those real candidates is a
  separate conversation, not part of this round.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/Scripts/python -m pytest tests/test_memory_sweep.py tests/test_pretooluse_gate.py` | Hermetic tests; touches nothing real |
| `simplex memory write --type event … --scope global [--supersedes N]` | Writes a real memory.db row (throwaways here, retired in B7) |
| `simplex memory sweep` | Runs the weekly proposal now — queues real candidates too (B2 callout) |
| `simplex memory sweep --review` | Lists the queue; now drops inactive ids first and persists |
| `simplex memory sweep --approve N` | Retires a queued id; GONE for a dropped one; ERROR for a never-queued one |
| `simplex memory retire N --reason "…"` | Soft-retires an entry; `simplex memory restore N --reason "…"` reverses it |
| `simplex memory search --query "…"` | Read-only recall check |
| `simplex ticket update --id … --note "…"` | Adds a note (bumps updated_at — the "touch" the gate looks for) |
| `python -c "… hooks.db …"` | Read-only look at the last ticket-gate event |

Nothing here spends model tokens. B1-B5 and B7 write to memory.db (throwaways, cleaned up);
B2 and B5 write the sweep state file; C1 adds one note to SIMP-D2-099.
