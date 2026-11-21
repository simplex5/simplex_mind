# Hermes doctor line — manual tests (SIMP-D1-256)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-17_hermes-doctor-line-manual-tests_reviewed.md`. Ticket SIMP-D1-256 closes only on your marks.

**Verified against:** develop-hermesTUI at dd992ad in `/home/simplex/projects/simplex_mind-hermes` (this file lives on develop at 26551ed, like the Hermes epic's checklist)
**Covers:** src/utils/agent_skills/hermes_bridge/doctor_stop_adapter.py, src/utils/agent_skills/hermes_bridge/wiring.py, AGENTS.md (all on develop-hermesTUI)
**Branch under test:** `develop-hermesTUI` in the Hermes worktree — this check is only valid on a checkout that
carries the code (develop has no Hermes adapters; the main checkout stays on `develop`).

What changed: under Claude Code a Stop hook prints `[doctor: healthy, N warnings]` (or `[doctor: DEGRADED - ...]`)
after a reply of a brain session. Hermes had nothing like it. Now `doctor_stop_adapter.py` runs the same doctor
check at the end of every Hermes turn and puts the line into the model's context at the start of your next
message. Hermes has no way to show a hook's line to you, so the agent still runs `simplex doctor` itself after
brain work and puts its `RESULT:` line in its footer (AGENTS.md, "Hermes on this branch").

## Prerequisites

- [ ] **P1.** A terminal (Linux):
      ```
      cd /home/simplex/projects/simplex_mind-hermes && git branch --show-current && git log -1 --format=%h
      ```
      Pass: `develop-hermesTUI`, then `dd992ad` or a later commit.
      Fail: another branch name. Then this checklist does not apply to what is checked out.
- [ ] **P2.** The Hermes epic's setup step B2 (`testing/2026-11-15/01-2026-11-15_hermes-integration-manual-tests.md`)
      has not been applied on this machine yet, or was applied before 2026-11-17: B1 below re-applies it with the
      new hook. Nothing to type; tick it once you have read this.

---

## A. Automated checks

- [ ] **A1. The adapter's and the wiring's tests pass.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && /home/simplex/projects/simplex_mind/venv/bin/python -m pytest tests/test_hermes_bridge.py tests/test_hermes_wiring.py
      ```
      Pass: the last line reads `N passed in` and a time, with no `failed` or `error` (`141 passed in 19.40s` on 2026-11-17). <!-- src: pytest summary -->
      Fail: any `failed` or `error`. Paste the last five lines.

- [ ] **A2. The wiring lists the adapter on on_session_end, and develop's hook maps to it.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes/src/utils/agent_skills && /home/simplex/projects/simplex_mind/venv/bin/python -c "from hermes_bridge import wiring; print([h.event for h in wiring.HOOKS if h.adapter == 'doctor_stop_adapter.py']); print(wiring.DEVELOP_HOOKS['src/utils/agent_skills/doctor_stop.py'])"
      ```
      Pass, two lines: <!-- src: hermes_bridge/wiring.py HOOKS, DEVELOP_HOOKS -->
      ```
      ['on_session_end']
      ('doctor_stop_adapter.py', '')
      ```
      Fail: `[]`, or a first item `None` on the second line.

- [ ] **A3. The daily merge is in step and asks nothing of you.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && /home/simplex/projects/simplex_mind/venv/bin/python scripts/hermes_sync.py
      ```
      Pass: a line starting `OK develop-hermesTUI` that ends `in step` (or one saying it would merge new develop commits), and no line starting `WARN needs you`. <!-- src: scripts/hermes_sync.py main -->
      Fail: `WARN needs you: ...` naming `doctor_stop.py`.

---

## B. Your real Hermes

- [ ] **B1. The setup dry run would write the new hook.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && /home/simplex/projects/simplex_mind/venv/bin/python scripts/hermes_setup.py | grep -A6 "on_session_end:" | grep -c "hermes_bridge/doctor_stop_adapter.py"
      ```
      Pass: `1` (the dry run's `on_session_end:` block lists the ingest adapter, then the doctor adapter). <!-- src: scripts/hermes_setup.py dry run, the "WOULD config.yaml: hooks" block from wiring.HOOKS -->
      Fail: `0`. Run the command without the two `grep`s and paste any `ERROR` line.
      Expected, do not report: a line `ERROR ... hooks.db holds data of its own` means a database file in the worktree
      is not yet a link; it is the setup's own refusal, explained in its message.

- [ ] **B2. Apply it.** This changes `~/.hermes/config.yaml` (backed up first under `~/.hermes/simplex-backups/`).
      ```
      cd /home/simplex/projects/simplex_mind-hermes && /home/simplex/projects/simplex_mind/venv/bin/python scripts/hermes_setup.py --apply | tail -3
      ```
      Pass: the last lines start `OK` and none starts `ERROR`. <!-- src: scripts/hermes_setup.py main -->
      Fail: an `ERROR` line; the setup restores the config whole on failure. Paste it.

- [ ] **B3. A Hermes brain session gets the doctor line on the next message.** Quit Hermes if it is running.
      In a terminal, note the time, then start Hermes in the worktree:
      ```
      cd /home/simplex/projects/simplex_mind-hermes && mkdir -p .work/SIMP-D1-256/check && date -u '+%F %T' > .work/SIMP-D1-256/check/T0 && hermes
      ```
      Type `say ok`, wait for the answer, then type:
      ```
      Quote, word for word, any line in the context added before this message that starts with [doctor:
      ```
      Pass: Hermes quotes a line starting `[doctor: healthy,` or `[doctor: DEGRADED -`. <!-- src: doctor_stop.py summarize; hermes_bridge/doctor_stop_adapter.py; protocol_gate_adapter.py drain_markers -->
      Fail: Hermes says there is no such line.
      Expected, do not report: a DEGRADED line is a true doctor result, not a fault of this change; run
      `simplex doctor` to see which checks fail.

- [ ] **B4. The run is in the hook log.** In a second terminal, while Hermes is still open:
      ```
      cd /home/simplex/projects/simplex_mind && T0=$(cat /home/simplex/projects/simplex_mind-hermes/.work/SIMP-D1-256/check/T0) && test -n "$T0" && venv/bin/python -c "import sqlite3,sys; print(sqlite3.connect('file:database/hooks.db?mode=ro', uri=True).execute(\"select count(*) from hook_events where hook='doctor_stop' and outcome='fired' and created_at >= ?\", (sys.argv[1],)).fetchone()[0])" "$T0"
      ```
      Pass: a number of 1 or more (one per turn ended since B3's start). <!-- src: doctor_stop.py main, _done("fired", reason) -->
      Fail: `0` (the hook did not run, or the worktree's hooks.db is not the main checkout's: B2 not applied).

- [ ] **B5. Clean up.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && rm -f .work/SIMP-D1-256/check/T0
      ```
      Pass: no output.

---

## Known limits

- Accepted limit (SIMP-D1-256 F1): under Hermes the doctor line does not follow a delegated subagent's brain edit
  in a project session (the edit is flagged under the child's session id, and child turns are skipped).
- Accepted limit (SIMP-D1-256 F2): Hermes fires the end-of-turn event once more when a session closes, so one
  extra doctor line can wait until that session is resumed.
- Accepted limit (SIMP-D1-256 F4): in a project session, a brain edit followed by a compaction in the same turn
  (Hermes gives the session a new id) brings no doctor line. AGENTS.md has the agent run `simplex doctor` after
  brain work in every case.
- The line reaches the model only; Hermes shows no hook line to you. The `RESULT:` line in the agent's footer is
  what you see.
- Not checked: whether Hermes's async delegation or kanban children also carry `platform: "subagent"`. One that
  does not would run doctor (about 0.75 s) on each of its turns and leave a line nobody reads.
- Not covered: a project session with a brain edit (the tests cover it with a fed payload; no step here).
- Not tested on Windows or macOS: the adapter's command path on those systems.
- Related, not part of this ticket: the project relay's own check for a subagent has the compaction problem this
  adapter avoids (SIMP-D1-257, recorded, not worked yet).

## Dev command appendix

| Command | What it does |
|---|---|
| `.../venv/bin/python -m pytest tests/test_hermes_bridge.py tests/test_hermes_wiring.py` | The adapter and wiring tests, no spend |
| `.../venv/bin/python scripts/hermes_sync.py` | Dry run of the daily develop merge, writes only its log under `logs/` |
| `.../venv/bin/python scripts/hermes_setup.py` | Dry run of the Hermes setup, writes nothing |
| `.../venv/bin/python scripts/hermes_setup.py --apply` | Writes `~/.hermes/config.yaml` (backup first) and the database links |
| `hermes` | Starts Hermes. **Spend:** every message is a model call |
| `venv/bin/python -c "import sqlite3 ..."` | Read-only count from `database/hooks.db` |

Nothing here writes anything unless a step says so (B2 writes your Hermes config; B3 and B5 a file under `.work/`).
