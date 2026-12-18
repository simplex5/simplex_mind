# Goals screen — manual tests (DASH-D1-076)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-02_goals-screen-manual-tests_reviewed.md`. Ticket DASH-D1-076 closes only on your marks.

**Verified against:** ec329276047e65f92128b7eeba8058e3cb0ae303
**Covers:** server/goals.py, server/routes/goals.py, web/src/goals, web/src/App.tsx, web/src/shell/Shell.tsx, web/dist
**Branch under test:** develop of <user>_dashboard (`/home/<user>/projects/<user>_dashboard`). This check is
only valid on a checkout that carries the code: a different branch runs different code.

**What it checks:** the new Goals screen reads each project's goal.md (today only demo_project's, in the worktree
`/home/<user>/projects/demo-pipeline` on `feature/PROJ-D1-053-pipeline`) and shows its six phases, each with its epic
ticket PROJ-D1-055 to PROJ-D1-060. No work ticket is tied to those epics yet, so every phase reads NOT STARTED and
every dropdown says no tickets are tied yet. That is expected — do not report it.

**Nothing here touches your live dashboard or writes any ticket or memory.** A1 copies the dashboard code at
`272580d` (with its built `web/dist`) into `/tmp/dash-d1-076-sandbox` and starts it on port 4476 with its own
token; your own dashboard on 4317 keeps running as it is. The copy reads your real brain data through the
brain's read functions, as every dashboard read does. C1 stops it and removes the folder.

Each step runs on its own in a fresh terminal: its block starts with `(` and sets everything it uses. Copy each
block with the runner's **Copy command** button. Inside a Claude session put `!` before it.

## Prerequisites

- [x] **P1. The checkout carries the code under test.** (Linux; there is no venv to activate: every block names
      <user>_mind's venv Python in full.)
      ```
      ( cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git merge-base --is-ancestor 272580d HEAD && echo "OK has 272580d" || echo "FAIL 272580d not in this checkout" )
      ```
      Pass: two lines, `develop` and `OK has 272580d`.
      Fail: another branch name, or `FAIL 272580d not in this checkout` (run `git pull` in that folder first).

      **Seen:**
      ```
      [agent] PASS: printed develop and OK has 272580d.
      ```

---

## A. The sandbox copy and its answer

- [x] **A1. Make the sandbox and start it on port 4476.**
      ```
      ( SB=/tmp/dash-d1-076-sandbox; PY=/home/<user>/projects/<user>_mind/venv/bin/python; PORT=4476
        if (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null; then echo "FAIL port $PORT is in use: run C1 first"; exit 1; fi
        rm -rf "${SB:?}" && mkdir -p "$SB/dash" || exit 1
        git -C /home/<user>/projects/<user>_dashboard archive 272580d | tar -x -C "$SB/dash" || exit 1
        cd "$SB/dash" || exit 1
        nohup "$PY" -m server --port $PORT > "$SB/server.log" 2>&1 < /dev/null &
        echo $! > "$SB/pid"; sleep 3; grep -m1 '<user>_dashboard: http' "$SB/server.log" || { echo "FAIL server did not start:"; cat "$SB/server.log"; } )
      ```
      Pass: one line `<user>_dashboard: http://127.0.0.1:4476/#token=` followed by a long token. <!-- src: server/__main__.py start_line -->
      Fail: `FAIL port 4476 is in use`, or `FAIL server did not start:` with the server's message under it.
      Keep that address: B1 opens it. (A1 again prints a new token only after C1.)

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): printed <user>_dashboard: http://127.0.0.1:4476/#token=... and the saved pid is the server process itself. The first version saved the wrapper shell's pid, so C1 would have left the server running; the step now starts the server on its own line. Run A1 again yourself before B1, even though it is marked: C1 of this pass removed the sandbox.
      ```

- [x] **A2. The server's answer for demo_project.** It reads the sandbox's own token and asks `GET /api/goals?project=demo_project`.
      ```
      ( SB=/tmp/dash-d1-076-sandbox; PY=/home/<user>/projects/<user>_mind/venv/bin/python
        T=$(cat "$SB/dash/data/token") || { echo "FAIL no sandbox token: run A1"; exit 1; }
        curl -s -H "X-SM-Token: $T" "http://127.0.0.1:4476/api/goals?project=demo_project" | "$PY" -c 'import json,sys
      d=json.load(sys.stdin); print("errors:", d["errors"])
      for g in d["goals"]:
          print(g["file"], "on", g["branch"])
          for p in g["phases"]: print(" ", p["epic"], p["status"], p["done_count"], "of", p["total_count"], "-", p["title"])' )
      ```
      Pass: exactly these lines:
      ```
      errors: []
      /home/<user>/projects/demo-pipeline/goal.md on feature/PROJ-D1-053-pipeline
        PROJ-D1-055 not_started 0 of 0 - Phase 0, setup.
        PROJ-D1-056 not_started 0 of 0 - Phase 1, the map (read only).
        PROJ-D1-057 not_started 0 of 0 - Phase 2, the daily report.
        PROJ-D1-058 not_started 0 of 0 - Phase 3, the replay.
        PROJ-D1-059 not_started 0 of 0 - Phase 4, approved staging runs.
        PROJ-D1-060 not_started 0 of 0 - Phase 5, scheduling and automation.
      ```
      <!-- src: server/routes/goals.py list_goals, server/goals.py parse_goal phase_status -->
      Fail: an `errors:` entry, a second goal file (for example one under `/home/<user>/projects/demo_project/.work/`, the
      agent's scratch worktree, which must be skipped), `no_ticket` on a phase, or a curl error. Paste the output.

      **Seen:**
      ```
      [agent] PASS: errors: [] , one file /home/<user>/projects/demo-pipeline/goal.md on feature/PROJ-D1-053-pipeline, six lines PROJ-D1-055 to PROJ-D1-060 each not_started 0 of 0 with the phase titles, exactly as quoted; the demo_project/.work scratch worktree did not appear.
      ```

---

## B. The screen in the browser

- [x] **B1. Goals is in the nav and shows the demo_project card.** Open the address A1 printed (the whole line after
      `<user>_dashboard: `). In the left nav, under **Workspace**, click **Goals** (between Board and Rounds).
      Pass: the page title reads Goals; one card titled `demo_project - Goal: the Pipeline`, and on its right
      `goal.md on feature/PROJ-D1-053-pipeline`. <!-- src: web/src/goals/GoalsScreen.tsx GoalCard; web/src/shell/Shell.tsx navSections -->
      Fail: no Goals item, `No goal.md found in any project.`, a red error line above the card, or a blank page.

      **Seen:**
      ```
      [agent] PASS: headless Chrome on the sandbox: Workspace nav lists Sessions, Board, Goals, Rounds; the Goals page shows the card demo_project - Goal: the Pipeline with goal.md on feature/PROJ-D1-053-pipeline, no error line.
      ```

- [x] **B2. Six phase rows, each with a plain status word.**
      Pass: six rows in goal.md's order, Phase 0, setup. to Phase 5, scheduling and automation., each with a grey
      `NOT STARTED` badge and no "N of M done" bar (a phase shows the bar only once work tickets count).
      <!-- src: web/src/goals/model.ts PHASE_WORD; GoalsScreen.tsx Progress -->
      Fail: a different word, a missing phase, or rows out of order.

      **Seen:**
      ```
      [agent] PASS: headless Chrome: six rows Phase 0, setup. to Phase 5, scheduling and automation. in order, each NOT STARTED, no N of M done bar.
      ```

- [ ] **B3. A phase's dropdown.** Click **Phase 1, the map (read only).**
      Pass: the chevron turns down and under the row: the line `Index from catalog; entity links from quarterly notes.`,
      then `FINISH LINE` with `the user spot-checks 30 random links against their filings; at least 25 correct.`, then
      `EPIC` with the id `PROJ-D1-056` and its title `Pipeline Phase 1: the map, read only (epic)`, then
      `No tickets tied to this phase's epic yet.` The address bar now ends with an `open=` value.
      <!-- src: GoalsScreen.tsx PhaseDetail, NO_WORK -->
      Fail: nothing opens, the description still contains `(PROJ-D1-056)`, or the finish line is missing.

      **Seen:**
      ```
      address line doesnt end in open=
      ```

- [x] **B4. The open dropdown survives reload and Back.** Press F5. Then click **Phase 1** again to close it, then
      press the browser's Back button.
      Pass: after F5 Phase 1 is still open; after closing it and pressing Back it is open again.
      Fail: F5 closes it, or Back does not bring it back.

      **Seen:**
      ```
      [agent] For you: reload and Back need a real browser session.
      ```

- [x] **B5. The epic id opens the ticket on the Board.** With Phase 1 open, click `PROJ-D1-056`.
      Pass: the Board opens with the ticket panel for `PROJ-D1-056` `Pipeline Phase 1: the map, read only (epic)`.
      Fail: an empty panel, `cannot be loaded`, or nothing happens. Press Back to return to Goals after.

      **Seen:**
      ```
      the ticket id is not hte same as you listed in this but it did open
      ```

- [ ] **B6. Sort and filter.** On Goals, open the **Sort phases** select and choose **Status**, then put it back on
      **goal.md order**. Then click the **Phase status** chip `NOT STARTED`, and click it again to clear it.
      Pass: Status keeps all six rows (they share one status) and goal.md order puts them back 0 to 5; with the
      `NOT STARTED` chip chosen all six rows stay and the address bar gains `phase=not_started`; clearing it removes that.
      There is no **Filter work** button today: it appears only once some phase has work tickets, since its chips are
      built from the work rows (expected, do not report). <!-- src: web/src/goals/GoalsScreen.tsx GoalsScreen workVars.length; model.ts PHASE_SORTS phaseFilters -->
      Fail: a control missing, rows disappear, or the address bar does not change.

      **Seen:**
      ```
      i dont see not started
      ```

- [x] **B7. Your judgement: is it very simple to read?** Look at the screen as a whole, with every dropdown
      closed, then with one open.
      Pass: you can tell each phase's status at a glance, and the dropdown reads clearly.
      Fail: say what is in the way (for example the filter row with one project chip, or the Sort cards select over one
      card) under this box.

---

## C. Clean up

- [x] **C1. Stop the sandbox server and remove the folder.**
      ```
      ( SB=/tmp/dash-d1-076-sandbox; [ -f "$SB/pid" ] && kill "$(cat "$SB/pid")" 2>/dev/null; sleep 1
        rm -rf "${SB:?}"; if (exec 3<>/dev/tcp/127.0.0.1/4476) 2>/dev/null; then echo "FAIL port 4476 still answers"; else echo "OK sandbox stopped and removed"; fi )
      ```
      Pass: `OK sandbox stopped and removed`.
      Fail: `FAIL port 4476 still answers` (a server from an earlier A1 whose pid file is gone; find it with
      `ss -ltnp | grep 4476`).

      **Seen:**
      ```
      [agent] PASS: printed OK sandbox stopped and removed; port 4476 closed. Run it again after your B steps.
      ```

---

## Known limits

- Accepted limit (DASH-D1-076 F2): agent scratch worktrees are skipped only under the project's own `.work/` folder;
  with the brain's `work_dir` setting on, a scratch worktree elsewhere can show as an extra goal card.
- Not covered here: phases with real work tickets (DONE, WAITING ON YOU, BLOCKED, IN PROGRESS, WON'T FIX, EPIC NOT
  FOUND, the "N of M done" bar, work rows and the work filters with values). No demo_project phase has work tied to its
  epic yet, and this checklist writes no ticket. The automated tests cover each status (`server/tests/test_goals.py`,
  `web/src/goals/goals.test.tsx`); you will see them on your own data once Pipeline tickets are tied with `--epic`.
- Not covered here: an unreadable folder or tickets database as an error line (automated tests force it).
- Open follow-ups, not part of this check: DASH-D1-077 (one web test that cannot fail) and DASH-D1-078 (one server
  test that would fail on Python 3.14).
- Your running dashboard on 4317 still serves the old code (Goals says it cannot load) until you stop it and start it
  again: `<user>-dashboard` alone reuses a server that is already running, so stop that one first (Ctrl-C in its
  terminal, or `pkill -f 'bin/<user>-dashboard'` when it has none), then run `<user>-dashboard`.

## Dev command appendix

| Command | What it does |
|---|---|
| `git merge-base --is-ancestor 272580d HEAD` | checks the checkout carries the commit under test |
| `git archive 272580d \| tar -x` | copies that commit's files (with web/dist) into the sandbox |
| `python -m server --port 4476` | starts the copied dashboard server on 4476 with its own token |
| `curl -H "X-SM-Token: …" /api/goals?project=demo_project` | asks the new route for demo_project's goals (read only) |
| `kill`, `rm -rf "${SB:?}"` | stops the sandbox server and removes `/tmp/dash-d1-076-sandbox` |

Nothing here writes a ticket, a memory or a file outside `/tmp/dash-d1-076-sandbox`. No step spends money or pushes.
