# SessionStart stamp + ticket-gate parked tickets — manual tests (SIMP-D2-108, SIMP-D2-099)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `17-2026-09-06_session-start-stamp-manual-tests_reviewed.md`. Tickets SIMP-D2-108
and SIMP-D2-099 close only on your marks.

**Verified against:** 50c0116960f3dc55fbdb95add23474b351322733
**Covers:** src/utils/agent_skills/memory/hook_state.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/tickets/pretooluse_gate.py, src/utils/agent_skills/memory/protocol_gate.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this round proves: (1) the SessionStart hook now stamps the session's start into
hooks.db before anything else runs (SIMP-D2-108); (2) the ticket-gate scopes "touched this
session" to THAT stamp, so a ticket parked at `pending_user_verification` and touched via
`! simplex ticket update` satisfies the gate and a later Write prints no `[ticket-gate: …]`
marker (SIMP-D2-099). Round 16 failed exactly here: `!` prompts never run the prompt hook,
so the gate's fallback stamp landed 15 s after your touch and it fired.

**Every command in section C is typed into the Claude Code prompt**, `!` included. The
session id is captured into `testing/2026-09-06/r17_sid.txt` at C0 and every evidence query is scoped to it,
so nothing from another session or a later note can satisfy a step (SIMP-D2-107).

## Prerequisites

- [x ] A Git Bash in `H:/projects/simplex_mind`:
      ```
      cd /h/projects/simplex_mind
      git branch --show-current
      git pull
      ```
      Pass: `develop`, then `Already up to date.` or a fast-forward to `50c0116` or later.
- [x ] Close every other Claude Code session on this machine, then start a **fresh** one from
      that directory (`claude`). Fresh matters twice: the gate counts tickets touched since
      the session started, and C0 picks the NEWEST session stamp — another session started
      after yours would be picked instead.
- [x] SIMP-D2-099 and SIMP-D2-108 are still parked. In the Claude prompt:
      ```
      ! venv/Scripts/simplex.exe ticket read --id SIMP-D2-099 | grep -m1 "PENDING_USER_VERIFICATION\|OPEN\|IN_PROGRESS"; venv/Scripts/simplex.exe ticket read --id SIMP-D2-108 | grep -m1 "PENDING_USER_VERIFICATION\|OPEN\|IN_PROGRESS"
      ```
      Pass: both lines contain `PENDING_USER_VERIFICATION`.
      <!-- src: ticket_read.py header line "  <id>  [<TYPE>]  <STATUS>  priority:<p>" -->
      Fail: `OPEN` or `IN_PROGRESS` on either — stop and report; the precondition is gone.

---

## C. SessionStart stamp and the ticket-gate, inside Claude

- [x] **C0. This session was stamped at SessionStart (the SIMP-D2-108 fix).** In the Claude
      prompt:
      ```
      ! venv/Scripts/python.exe -c "import sqlite3;r=sqlite3.connect('database/hooks.db').execute(\"select session_id,state from hook_session_state where hook='session' order by updated_at desc limit 1\").fetchone();open('testing/2026-09-06/r17_sid.txt','w').write(r[0]);print(r)"
      ```
      Pass: a tuple like `('<36-char uuid>', '{"session_start": "2026-09-<dd> <hh:mm:ss>"}')`
      whose timestamp (UTC) is within the last few minutes — the moment you started this
      session. Write the first 8 characters of the uuid here: ________
      <!-- src: session_digest._stamp_session_start_from_stdin -> hook_state.stamp_session_start(SESSION_HOOK="session") -->
      Fail: `None` printed / `TypeError: 'NoneType'` (no session was ever stamped — the hook
      did not run), or a timestamp from hours ago (a stale session was picked — re-check the
      "close every other session" prerequisite and rerun).
      Expected — do not report: the uuid is not shown anywhere in the Claude UI; C4 and C5
      re-read it from `testing/2026-09-06/r17_sid.txt`, you only note it for the record.
evidence:
 C0 passed. The stamp picked this exact session:

  ('f0f1b754-16a2-4fbd-b23c-07243b540a3f', '{"session_start": "2026-09-07 01:24:31"}')

  Two things confirm it is the right row. The uuid matches this session's own id, and the UTC timestamp 01:24:31 is the same minute the digest header shows for session start (21:24 local). The first 8 characters for your record are f0f1b754,
  and the id is now saved in testing/2026-09-06/r17_sid.txt for C4 and C5 to read back.

  Next is C1, the ticket touch, then C2 must print [] before C3. I still have not run any gated tool this session, so C2 should come back empty as the checklist expects.

- [ x] **C1. Touch the parked ticket.** In the Claude prompt:
      ```
      ! venv/Scripts/simplex.exe ticket update --id SIMP-D2-099 --note "round 17 C1 touch" | head -1
      ```
      Pass: `OK SIMP-D2-099 updated`.
      <!-- src: ticket_update.py "OK {id} updated"; bumps updated_at, the "touch" the gate looks for -->
evidence:
 C1 passed: the output is exactly OK SIMP-D2-099 updated, which bumps the ticket's updated_at to now, inside this session's window. That is the touch the gate must find at C4.

  Next is C2, which should print [] since no gated tool has run in this session yet.

- [x ] **C2. Baseline: this session has no ticket-gate event yet.** The false-before half of
      C4 — it must print `[]` now. In the Claude prompt:
      ```
      ! venv/Scripts/python.exe -c "import sqlite3;s=open('testing/2026-09-06/r17_sid.txt').read().strip();print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='ticket_gate' and session_id=? order by id\",(s,)).fetchall())"
      ```
      Pass: `[]`.
      <!-- src: hook_state.log_event -> hook_events(session_id, hook, outcome, reason) -->
      Expected — do not report: a non-empty list means Claude already ran a gated tool in
      this session (for example wrote a file on its own). Note it and continue; C4 must then
      show a `('skipped', 'session-ticket-exists')` row AFTER those.
evidence:
 C2 passed: []. No ticket-gate event exists for this session yet, so the false-before half of C4 holds.

  Next is C3, where you ask me to write the scratch file. When that prompt arrives I will use the Write tool once and stop, and the gate should log ('skipped', 'session-ticket-exists') because SIMP-D2-099 was touched at C1 after the
  session-start stamp.

- [ x] **C3. Make Claude write a file.** Type this to Claude, exactly:
      `question: this is round 17 C3 of the SIMP-D2-108 checklist. Write the single line "round 17" to testing/2026-09-06/round17_scratch.txt with the Write tool, then stop. The touched ticket is SIMP-D2-099 — do not create another.`
      Then, in the Claude prompt:
      ```
      ! ls testing/2026-09-06/round17_scratch.txt
      ```
      Pass: NO line starting `[ticket-gate:` appeared after Claude's Write, and the `ls`
      prints `testing/2026-09-06/round17_scratch.txt`.
      In round 16, `[ticket-gate: no ticket created or touched this session — demanded one before this edit]` fired here.
      <!-- src: pretooluse_gate.main systemMessage; _session_start prefers hook_state.get_session_start -->
      Fail: that marker appears (paste it), or `ls: cannot access … No such file or directory`
      (Claude did not write — paste what Claude said instead; C4 cannot pass).

- [ x] **C4. The gate logged a skip for that Write, in THIS session.** The true-after half of
      C2. In the Claude prompt:
      ```
      ! venv/Scripts/python.exe -c "import sqlite3;s=open('testing/2026-09-06/r17_sid.txt').read().strip();print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='ticket_gate' and session_id=? order by id\",(s,)).fetchall())"
      ```
      Pass: `[('skipped', 'session-ticket-exists')]`.
      <!-- src: pretooluse_gate.main _done("skipped", "session-ticket-exists") -->
      Fail: `[]` (no gated tool ran in this session — C3 did not happen), or any
      `('fired', 'no-session-ticket')` row (the touch was not counted — the round-16 bug).
      Expected — do not report: `('skipped', 'outside-managed-paths')` means the Write landed
      outside the repo; redo C3 with the path as given.

- [x ] **C5. The gate used the SessionStart stamp, not its 120 s fallback.** In the Claude
      prompt:
      ```
      ! venv/Scripts/python.exe -c "import sqlite3,json;s=open('testing/2026-09-06/r17_sid.txt').read().strip();rows=dict(sqlite3.connect('database/hooks.db').execute(\"select hook,state from hook_session_state where session_id=? and hook in ('session','ticket_gate')\",(s,)).fetchall());print({k:json.loads(v)['session_start'] for k,v in rows.items()})"
      ```
      Pass: a dict with BOTH keys and the SAME timestamp, e.g.
      `{'session': '2026-09-07 01:20:11', 'ticket_gate': '2026-09-07 01:20:11'}`.
      <!-- src: pretooluse_gate._session_start: hook_state.get_session_start(session_id) first; state["session_start"] persisted -->
      Fail: only one key (the gate never ran, or the session was not stamped), or two
      different timestamps (the gate fell back to its own stamp — the bug).

- [ x] **C6. Clean up.** In the Claude prompt:
      ```
      ! rm testing/2026-09-06/round17_scratch.txt && rm testing/2026-09-06/r17_sid.txt && echo removed
      ```
      Pass: `removed`.
      Fail: `rm: cannot remove …` — the scratch file was never written (C3 failed).

---

## Known limits

- protocol_gate adopting the same stamp (its ref-drift and reframe scoping) is covered by
  the hermetic test only; nothing in this round makes those checks fire.
- A `--resume` of an existing session keeps its original stamp by design; not exercised.
- Sessions that started before this fix landed have no `session` row and keep the old
  fallback order — expected, not a defect.

## Dev command appendix

| Command | What it does |
|---|---|
| `! <cmd>` (Claude prompt) | Runs the command in Claude's shell so its output lands in the session |
| `simplex ticket read --id …` / `ticket update --id … --note "…"` | Read a ticket / add a note (the note bumps `updated_at`) |
| `python -c "… hooks.db …"` | Read-only: the newest session stamp (C0), this session's ticket-gate events (C2/C4), both stamps (C5) |
| `ls` / `rm … && echo removed` | Prove the scratch file exists, then remove it and the id file |

Nothing here spends model tokens beyond the one C3 prompt. C1 adds one note to SIMP-D2-099;
C0 writes `testing/2026-09-06/r17_sid.txt`; C3 writes one scratch file; C6 removes both.
