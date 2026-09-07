# Ticket-gate accepts a parked ticket touched this session — manual tests (SIMP-D2-099)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `16-2026-09-06_ticket-gate-parked-manual-tests_reviewed.md`. Ticket SIMP-D2-099 closes only on your marks.

**Verified against:** 9e0e503d7e2b85955205624d1c8929f01a15cf05
**Covers:** src/utils/agent_skills/tickets/pretooluse_gate.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this round proves: a ticket parked at `pending_user_verification` and touched in the
current Claude Code session satisfies the ticket-gate, so a Write in that session prints no
`[ticket-gate: …]` marker (SIMP-D2-099). Round 15 section C did not test this: its commands
were run in a plain Git Bash window, where `!` is shell syntax, so Claude never made the
Write and the evidence read a stale event from another session (SIMP-D2-107).

**Every command in section C is typed into the Claude Code prompt**, `!` included — that
prefix is what makes Claude run it. Nothing in this round runs in a bare terminal.

## Prerequisites

- [x ] A Git Bash in `H:/projects/simplex_mind`:
      ```
      cd /h/projects/simplex_mind
      git branch --show-current
      git pull
      ```
      Pass: `develop`, then `Already up to date.` or a fast-forward to `9e0e503` or later.
- [ x] Start a **fresh** Claude Code session from that directory (`claude`). A fresh session
      matters: the gate counts tickets touched since the session started, so a session that
      already touched some other open ticket would pass for the wrong reason.
- [x ] SIMP-D2-099 is still parked. In the Claude prompt:
      ```
      ! venv/Scripts/simplex.exe ticket read --id SIMP-D2-099 | grep -m1 "OPEN\|IN_PROGRESS\|PENDING_USER_VERIFICATION"
      ```
      Pass: the line contains `PENDING_USER_VERIFICATION`.
      <!-- src: ticket_read.py header line "  <id>  [<TYPE>]  <STATUS>  priority:<p>" -->
      Fail: `OPEN` or `IN_PROGRESS` — stop and report; the precondition is gone.

---

## C. Ticket-gate, inside Claude

- [ x] **C1. Touch the parked ticket.** In the Claude prompt:
      ```
      ! venv/Scripts/simplex.exe ticket update --id SIMP-D2-099 --note "round 16 C1 touch"
      ```
      Pass: first line `OK SIMP-D2-099 updated`.
      <!-- src: ticket_update.py "OK {id} updated"; bumps updated_at, the "touch" the gate looks for -->

- [ x] **C2. Baseline: no ticket-gate event since the touch.** This is the false-before half
      of C4 — it must print `[]` now. In the Claude prompt:
      ```
      ! venv/Scripts/python.exe -c "import sqlite3;t=sqlite3.connect('database/tickets.db').execute(\"select updated_at from tickets where id='SIMP-D2-099'\").fetchone()[0];print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='ticket_gate' and created_at>=? order by id\",(t,)).fetchall())"
      ```
      Pass: `[]`.
      <!-- src: hook_state.log_event -> hook_events(hook, outcome, reason, created_at); both DBs stamp CURRENT_TIMESTAMP (UTC), so the comparison is valid -->
      Expected — do not report: a non-empty list here means something already ran a gated
      tool after the touch (for example Claude wrote a file on its own). Note it and continue;
      C4 still has to show the skip.

- [ ] **C3. Make Claude write a file.** Type this to Claude, exactly:
      `question: this is round 16 C3 of the SIMP-D2-099 checklist. Write the single line "round 16" to testing/2026-09-06/round16_scratch.txt with the Write tool, then stop. The touched ticket is SIMP-D2-099 — do not create another.`
      Then, in the Claude prompt:
      ```
      ! ls testing/2026-09-06/round16_scratch.txt
      ```
      Pass: NO line starting `[ticket-gate:` appeared after Claude's Write, and the `ls`
      prints `testing/2026-09-06/round16_scratch.txt`.
      Before the fix, `[ticket-gate: no ticket created or touched this session — demanded one before this edit]` fired here.
      <!-- src: pretooluse_gate.main systemMessage; _has_session_ticket status IN ('open','in_progress','pending_user_verification') -->
      Fail: that marker appears (paste it), or `ls: cannot access … No such file or directory`
      (Claude did not write — paste what Claude said instead and stop; C4 cannot pass).
evidence:
[ticket-gate: no ticket created or touched this session — demanded one before this edit]

- [ ] **C4. The gate logged a skip for that Write.** The true-after half of C2. In the
      Claude prompt:
      ```
      ! venv/Scripts/python.exe -c "import sqlite3;t=sqlite3.connect('database/tickets.db').execute(\"select updated_at from tickets where id='SIMP-D2-099'\").fetchone()[0];print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='ticket_gate' and created_at>=? order by id\",(t,)).fetchall())"
      ```
      Pass: `[('skipped', 'session-ticket-exists')]` — exactly one row, and it is this one.
      <!-- src: pretooluse_gate.main _done("skipped", "session-ticket-exists") -->
      Fail: `[]` (no gated tool ran since the touch — C3 did not happen), or any row
      `('fired', 'no-session-ticket')` (the parked ticket did not count — the bug).
      Expected — do not report: `('skipped', 'outside-managed-paths')` means the Write landed
      outside the repo; redo C3 with the path as given.
evidence:
Record C4 as Fail, with this as the evidence instead of the []: the session's only ticket-gate event is one row, ('fired', 'no-session-ticket') at 01:10:19 UTC, which is the bug-shaped row the Fail line names. The [] is an artefact of the
  checklist anchoring on the ticket's last update, which my failure note on SIMP-D2-099 pushed past the event. That anchoring flaw is now noted on SIMP-D2-108 so the re-issued round captures the touch time into a shell variable at C1 instead.
- [ x] **C5. Clean up.** In the Claude prompt:
      ```
      ! rm testing/2026-09-06/round16_scratch.txt && echo removed
      ```
      Pass: `removed`.
      Fail: `rm: cannot remove …` — the file was never written (C3 failed).

---

## Known limits

- Only the `pending_user_verification` status is exercised; `open`/`in_progress` touches are
  covered by the hermetic tests (`tests/test_pretooluse_gate.py`), verified in round 15 A1.
- The check is only meaningful in a fresh session; if the session touched any other
  open/in_progress ticket before C1, C4 passes for the wrong reason.

## Dev command appendix

| Command | What it does |
|---|---|
| `! <cmd>` (Claude prompt) | Runs the command in Claude's shell so its output lands in the session |
| `simplex ticket read --id …` / `ticket update --id … --note "…"` | Read a ticket / add a note (the note bumps `updated_at`) |
| `python -c "… hooks.db …"` | Read-only: ticket-gate events since the ticket's last touch |
| `ls` / `rm … && echo removed` | Prove the scratch file exists, then remove it |

Nothing here spends model tokens beyond the one C3 prompt. C1 adds one note to SIMP-D2-099;
C3 writes one scratch file that C5 removes.
