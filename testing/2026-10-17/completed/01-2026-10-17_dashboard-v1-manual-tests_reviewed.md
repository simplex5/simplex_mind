# Dashboard v1 — manual tests (DASH-D1-004, DASH-D1-005, DASH-D1-006)

This checks the first version of <user>_dashboard: the local server, the checklist runner, the
Board, the Overview and Memory. You can run most of it **inside the dashboard itself**: section D
opens this very checklist in the runner, and its Send back writes the reviewed file you return.
If the runner fails you, mark this file by hand instead and send it back as
`01-2026-10-17_dashboard-v1-manual-tests_reviewed.md`. DASH-D1-004 and DASH-D1-005 close only on
your marks, and so does DASH-D1-006 (the `<user>-dashboard` command).

**Verified against:** 3f484d2c16cbcd6e1667de0a170d81a11ee4be7c
**Corrected:** after round 1 (your marks of 2026-10-17) and the Evidence box on every step (DASH-D1-004): E1 has you paste the two numbers in its `EVIDENCE` box, and E3 compares with them; D2 pastes evidence into a passing step's box with no click; the new step D6 checks that an unmarked step has a box and keeps its text; F1 stops the dashboard, checks the port is free and starts it again before it is marked, because the old F1 stopped the server the runner needs to send back (DASH-D1-006). Re-run D6, E1, E3 and F1, then Send back.
**Covers:** server/, web/src/, bin/<user>-dashboard
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code. <user>_mind itself is on its
`<user>_dashboard` branch, and the server imports that branch's brain code.
**Corrected:** re-stamped against 3c29d40 (DASH-D1-046, commit 492188f); every step re-checked
against that code. D1's Pass line quoted the opening of an HTML comment in backticks and said none
appeared on the page; since the fix the runner shows a marker written in backticks, so that line
contradicted its own text (and before the fix the same unclosed marker hid D2, D3 and D4's title).
D1 now checks that D4's real source note stays hidden. A2 and A3 no longer quote the test counts of
4a1fdc6 (115 and 142): they pass on a summary with no failure, the counts of 3c29d40 given as an
example. A1 cites the build script as it is now and names the large-chunk notice. B1 says to stop a
dashboard that is already running. C6 checked a read-only Board; the Board moves tickets by drag
since DASH-D1-035, so C6 now reads the toolbar line only and moves nothing. Known limits no longer
call the Board and Memory read only or list built screens as not built. The prerequisite asks for
`3c29d40`.

## Prerequisites

You need two terminal windows. Terminal 1 runs the server; terminal 2 runs the checks. The
dashboard has no venv of its own: the server runs on <user>_mind's venv, called by its full
path, so nothing has to be activated.

- [x] Terminal 1 and terminal 2 are both in the dashboard folder:
      ```
      cd /home/<user>/projects/<user>_dashboard
      ```
- [x] `git branch --show-current` prints `develop`.
- [x] `git log -1 --format=%h` prints `3c29d40` or a later commit.
- [x] `node --version` prints `v22.` followed by more digits.

---

## A. It builds and its tests pass

- [x] **A1. The web app installs and builds.**
      ```
      cd /home/<user>/projects/<user>_dashboard/web && npm install && npm run build
      ```
      Pass: the last line reads `✓ built in` followed by a time.
      <!-- src: web/package.json scripts.build (npm run typecheck && vite build), scripts.typecheck (tsc --noEmit) -->
      Fail: any `error TS` line, or `npm ERR!`. Paste the last 20 lines.
      > `npm install` downloads packages the first time (no cost). A few `npm warn` lines about
      > funding or deprecated packages are expected — do not report.

      > Expected, do not report: a notice `Some chunks are larger than 500 kB` before the last
      > line. It is a warning, not an error, and has its own ticket (DASH-D1-052).

- [x] **A2. The web tests pass.**
      ```
      cd /home/<user>/projects/<user>_dashboard/web && npm test
      ```
      Pass: a line reads `Tests  N passed (N)`, the same number twice, with no `failed` on it. On
      3c29d40 it read `Tests  633 passed (633)`; a later commit may have more tests.
      <!-- src: web/package.json scripts.test (vitest run); the 633 is the run recorded at the 3c29d40 merge (DASH-D1-046 note) -->
      Fail: a `failed` count on the `Tests` line, for example `Tests  1 failed | 632 passed (633)`.
      Paste the summary lines.

- [x] **A3. The server tests pass.**
      ```
      cd /home/<user>/projects/<user>_dashboard && ~/projects/<user>_mind/venv/bin/python -m pytest
      ```
      Pass: the last line reads `N passed in` followed by a time, with no `failed` or `error` on it.
      On 3c29d40 it read `673 passed in` and a time; a later commit may have more tests.
      <!-- src: pyproject.toml [tool.pytest.ini_options] testpaths = ["server/tests"]; the 673 is the run recorded at the 3c29d40 merge (DASH-D1-046 note) -->
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.
      > The tests build a temporary brain; none of them reads or writes your real databases or
      > checklists.

## B. The server answers only you

- [x] **B1. In terminal 1, start the dashboard with its one command.** It works from any folder.
      If the dashboard is already running in some terminal, press Ctrl-C there first.
      ```
      <user>-dashboard
      ```
      Pass: it prints `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`,
      keeps running, and your browser opens on the dashboard's Overview by itself.
      <!-- src: bin/<user>-dashboard -->
      Fail: `<user>-dashboard: command not found`, a line starting `<user>-dashboard:` that names
      a problem, or a traceback. Paste it.
      > If the app's code changed since its last build, it first prints
      > `<user>-dashboard: building the web app` and takes a few seconds — expected, do not report.
      > The line `<user>_dashboard: http://127.0.0.1:4317/#token=…` above it is the server's own
      > start line; you no longer need to copy it.
      Leave terminal 1 running until section F.

- [x] **B2. In terminal 2: without the token, the data is refused.**
      ```
      curl -s http://127.0.0.1:4317/api/health; echo
      ```
      Pass: `{"error": "not linked: open the URL the server printed at start (http://127.0.0.1:4317/#token=<token>)"}`
      <!-- src: server/app.py token check -->
      Fail: anything containing `"ok": true`. Paste it.
      > The `<token>` in that message is literal text; the server never prints the real token in
      > an answer — expected, do not report.

- [x] **B3. With the token, it answers.**
      ```
      T=$(cat /home/<user>/projects/<user>_dashboard/data/token); curl -s -H "X-SM-Token: $T" http://127.0.0.1:4317/api/health; echo
      ```
      Pass: `{"ok": true, "version": "0.1.0", "brain_root": "/home/<user>/projects/<user>_mind", "brain_found": true}`
      <!-- src: server/routes/health.py -->
      Fail: a 401 message, or `"brain_found": false`. Paste it.

- [x] **B4. A request that pretends to come from another site is refused, even with the token.**
      ```
      T=$(cat /home/<user>/projects/<user>_dashboard/data/token); curl -s -o /dev/null -w '%{http_code}\n' -H "Host: evil.example" -H "X-SM-Token: $T" http://127.0.0.1:4317/api/health
      ```
      Pass: `403`. <!-- src: server/auth.py host check -->
      Fail: `200`.

- [x] **B5. The server listens on this computer only.**
      ```
      ss -ltn | grep 4317
      ```
      Pass: exactly one line, containing `127.0.0.1:4317`.
      Fail: a line with `0.0.0.0:4317` or `*:4317` — then it is reachable from your network.

- [x] **B6. Running the command again while it is up just reopens the browser.** In terminal 2:
      ```
      <user>-dashboard
      ```
      Pass: it prints `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`,
      returns to the prompt, and a dashboard tab opens. Close that extra tab.
      Fail: an error, or a second server starting.

## C. Overview and Board

- [x] **C1. The dashboard opened linked.** Look at the browser tab B1 opened.
      Pass: the Overview screen shows, the sidebar footer shows a green `SERVER LINKED` badge,
      and the address bar reads `http://127.0.0.1:4317/overview` without the token.
      Fail: a blank page, or `NOT LINKED · OPEN THE URL THE SERVER PRINTED`. Paste what you see.

- [x] **C2. The Overview shows your real numbers.** The TODAY card has four readouts: Open
      tickets, Awaiting you, Pending checklists, Memories, and below it one card per registered
      project (<user>_mind first).
      Pass: Awaiting you is the same number as the count this prints:
      ```
      ~/projects/<user>_mind/venv/bin/<user> ticket list --all-projects --status pending_user_verification --limit 0 | grep "ticket(s) shown"
      ```
      (the line reads `N of N ticket(s) shown`; write N in this step's Evidence box).
      Fail: the numbers differ. Paste both.

      **Seen:**
      ```
      72 of 72
      ```

- [x] **C3. The Board's Awaiting you column holds the same tickets.** Click **Board** in the sidebar.
      Pass: five columns (Open · In progress · Blocked · Awaiting you · Done · 14 days), and the
      Awaiting you count badge equals N from C2.
      Fail: a different count, or a column missing. Paste what you see.
      > The Open column leaves out open considerations behind a `CONSIDERATIONS · N HIDDEN`
      > toggle, the way the digest's Open count does — expected, do not report.

- [x] **C4. A card opens its ticket.** Click any card.
      Pass: a panel opens on the right with the ticket's title, badges, findings and notes.
      Fail: nothing opens, or an error badge. Paste it.

- [x] **C5. An Awaiting-you card opens its checklist.** On the card **SHOP-D1-363** in Awaiting
      you, click **Open checklist**. (Its checklist lives in <user>_mind's `testing/`, not in
      app_test2's; this was the review's broken case.)
      Pass: the checklist runner opens with that checklist's steps.
      Fail: `checklist not found`, or no Open checklist button. Paste what you see.
      If SHOP-D1-363 is no longer in Awaiting you, use any other card with the button and say which.

- [x] **C6. The Board says its cards drag between columns. Do not drag one.** Look at the last line
      of text in the Board's toolbar.
      Pass: it reads `<n> TICKETS · <k>K TOKENS · DRAG CARDS BETWEEN COLUMNS`. Pointing at a card
      shows a grab cursor. Do not drag: a drop changes that ticket's status in the brain.
      <!-- src: web/src/screens/BoardScreen.tsx board-count (shown + " tickets · " + kTokens + "k tokens · " + DRAG_LINE), card cursor "grab"; web/src/screens/boardDrag.tsx DRAG_LINE = "drag cards between columns" -->
      Fail: the line reads `READ ONLY · STATUS CHANGES GO THROUGH CLAUDE` (an old build: restart the
      dashboard and reload), or the Board does not load. Paste the line.
      > Expected, do not report: the line may lack the `<k>K TOKENS ·` part, with a warn line above
      > the columns saying why: the conversation history cannot give token counts yet.

      > Moving a ticket on the Board (and the Still broken / Just move it dialog) has its own
      > checklist, `15-2026-10-17_board-drag-manual-tests.md` (DASH-D1-035).

## D. Run this checklist in the runner

- [x] **D1. Open this checklist from its ticket.** On the Board, find **DASH-D1-004** in Awaiting
      you and click **Open checklist**.
      Pass: this checklist renders with a `ROUND 01` header, its sections and step cards. In D4's
      card, the `PASS` row ends `with a Copy button. Then, in terminal 2:`, with nothing between
      `Copy button.` and `Then`: the source note written on that line stays hidden.
      <!-- src: web/src/checklist/parse.ts visibleLines (a comment closed on its own line is removed; a code span is copied as written), parseChecklist; web/src/checklist/blocks.tsx ClBlock (PASS row) -->
      Fail: text between `Copy button.` and `Then` in D4, D2 or D3 with no title, or
      `checklist not found`. Paste what you see.

- [x] **D2. Mark what you have done so far.** In the runner, mark the prerequisite boxes and the
      A, B and C steps the way they went: PASS, or FAIL with what you saw in the step's box. On one
      passing step, paste the output you got into its `EVIDENCE` box.
      Pass: the step-index dots turn green (pass) or red (fail), and the toolbar badge goes
      `SAVING` → `SAVED`.
      Fail: the badge shows `NOT SAVED`. Paste the error toast.

      **Seen:**
      ```
      im not sure what this step is proving, but i don't want you to spend more time on it just pass it
      ```

- [x] **D3. Marks survive a reload.** Press F5.
      Pass: every mark and the evidence from D2 are still there.
      Fail: marks gone.

- [x] **D4. Send it back.** Click **Send back** (top right of the runner).
      Pass: a toast `Reviewed file written`, and a line `reviewed: /home/<user>/projects/<user>_dashboard/testing/2026-10-17/01-2026-10-17_dashboard-v1-manual-tests_reviewed.md`
      with a Copy button. <!-- src: server/routes/checklist_write.py line_for_claude -->
      Then, in terminal 2:
      ```
      cd /home/<user>/projects/<user>_dashboard && git diff --no-index --stat testing/2026-10-17/01-2026-10-17_dashboard-v1-manual-tests.md testing/2026-10-17/01-2026-10-17_dashboard-v1-manual-tests_reviewed.md
      ```
      Pass: one file changed, with only insertions for your evidence and `[x]` changes.
      Fail: an error toast in the browser. Paste it.

- [x] **D5. Sending again asks before replacing.** Mark D1–D4 in the runner, then click **Send
      back** again.
      Pass: a dialog `Replace the reviewed file you sent before?`. Click **Replace**; the toast
      `Reviewed file written` shows again.
      Fail: no dialog (it replaced silently), or an error.

- [x] **D6. Every step has an Evidence box, marked or not.** Scroll to E2 below, which you have not
      marked yet. Type `unmarked note` in its `EVIDENCE` box, wait for `SAVED`, then press F5.
      Pass: E2 has an `EVIDENCE` box without being marked; after F5 it still holds `unmarked note`;
      neither PASS nor FAIL is lit on E2; and the meter's `N OF 29 MARKED` count did not go up when
      you typed. Leave the text there: when you mark E2 later it goes back as E2's evidence.
      <!-- src: web/src/checklist/StepCard.tsx (the evidence box on every step: `Evidence`, `What you saw` on a fail) -->
      Fail: E2 has no box until it is marked, the text is gone after F5, or E2 counts as marked.
      Paste what you saw.

## E. Memory, without touching the brain

Do E1–E3 without sending Claude a message in between: each message to Claude can itself record
a memory recall and change the count.

- [x] **E1. Note the memory access count before.**
      ```
      ~/projects/<user>_mind/venv/bin/python -c "import sqlite3;c=sqlite3.connect('file:/home/<user>/projects/<user>_mind/database/memory/memory.db?mode=ro',uri=True);print(c.execute('select count(*) from memory_access_log').fetchone()[0], c.execute('select sum(access_count) from memory_entries').fetchone()[0])"
      ```
      Pass: one line with two numbers. Paste that line in this step's
      `EVIDENCE` box, then mark E1 `PASS`.
      <!-- src: web/src/checklist/StepCard.tsx (the evidence box on every step: `Evidence`, `What you saw` on a fail) -->
      Fail: a traceback. Paste it.

      **Seen:**
      ```
      367 252
      ```

- [x] **E2. Browse memory.** Click **Memory** in the sidebar, type `<user>_dashboard` in the
      search box, and click entry **#367**.
      Pass: the detail shows the full text that begins `On 2026-10-16 the user started project
      <user>_dashboard`, a table with type `decision`, and `UNFILED` for its tree path.
      Fail: no result, or an error badge. Paste what you see.

- [x] **E3. Browsing wrote nothing.** Run the E1 command again.
      Pass: the same two numbers as in E1's Evidence box.
      Fail: either number is higher. Paste both lines.

      **Seen:**
      ```
      367 252
      ```

## F. Stop the server

- [x] **F1. Stop the dashboard, see the port freed, and start it again.** Do this before you mark
      F1: this page needs the server running to save the mark and to send the checklist back.
      1. Go to the terminal where `<user>-dashboard` is running (terminal 1 from B1; if B1 said
         `already running`, the terminal where you started it earlier) and press Ctrl-C.
      2. In terminal 2 run:
         ```
         ss -ltn | grep 4317 || echo "port 4317 is free"
         ```
      3. In the first terminal start it again:
         ```
         <user>-dashboard
         ```
      4. Close the new tab it opens and come back to this tab. Press F5 if the marks look stale.

      Pass: step 1 returns to the prompt with no traceback; step 2 prints `port 4317 is free`;
      step 3 prints `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`;
      this tab still shows your marks. Then mark F1 here.
      <!-- src: bin/<user>-dashboard (trap INT kills the server; the running-on line); server/auth.py load_or_create_token (the token in data/token is kept across restarts, so this tab stays linked) -->
      Fail: a traceback, step 2 prints a `LISTEN` line, or this tab shows an error after the restart.
      Paste what you saw.
      > Expected, do not report: while the server is stopped this tab cannot save, and may show a
      > load error. It recovers once the server is back.

---

## Known limits

- **What this checklist writes:** only a checklist's `_reviewed.md` twin (D4, D5) and its
  in-progress marks under `data/marks/` in the dashboard folder (git-ignored). Since it was written
  the dashboard gained other writes, each through the brain's own functions or into its own `data/`
  (CLAUDE.md.ref, Rules of the data 2): a ticket's status moved on the Board (DASH-D1-035), issue
  tickets, a memory's archive and restore, a new memory, notes and captures. None of them is used
  here; each has its own checklist under `testing/2026-10-17/`.
- **Evidence in the browser:** a safety copy of unsaved marks sits in that browser's storage until
  the next save or until the checklist is sent back.
- **Brain database upgrades:** reading tickets and memory goes through <user>_mind's own code.
  Like any `<user>` command, that may run <user>_mind's normal one-way database upgrades
  (rulings R-D4, R-D9).
- **Board layout at 1440 px:** the toolbar wraps onto two rows, and with the ticket panel open
  the board scrolls sideways.
- **Renumbered prerequisite boxes:** if a box is inserted at the top of a checklist, the marks on
  the boxes below it are dropped and named in a warning, never moved to another box.
- **Not covered here:** the screens built since (Captures and Issues, Verify, Sessions, Docs and
  notes, Rounds, Memory review), each with its own checklist under `testing/2026-10-17/`.
- **Not built yet:** an MCP server, and starting or steering Claude sessions from the dashboard
  (DASH-D1-037).
- **Two brain bugs found during the build, ticketed and not fixed:** SIMP-D1-100 (an empty
  `projects:` line in projects.yaml crashes the brain) and SIMP-D1-101 (a checklist path check
  that only works from <user>_mind's folder).

## Dev command appendix

| Command | What it does |
|---|---|
| `npm install` / `npm run build` / `npm test` (in `web/`) | Installs the web packages (first time downloads them, no cost), builds the app into `web/dist`, runs the web tests |
| `~/projects/<user>_mind/venv/bin/python -m pytest` | Runs the server tests against a temporary brain |
| `<user>-dashboard` | Builds the app if its code changed, starts the dashboard on 127.0.0.1:4317 and opens the browser; run again while up, it only opens the browser; Ctrl-C stops it |
| `~/projects/<user>_mind/venv/bin/python -m server` | The server alone, without the build or the browser (what `<user>-dashboard` runs); `--new-token` makes a new token |
| `curl … /api/health` | Asks the server whether it is up; with `-H "X-SM-Token: …"` it answers |
| `ss -ltn \| grep 4317` | Shows which address the server listens on |
| `<user> ticket list --all-projects --status pending_user_verification --limit 0` | The CLI's list of tickets awaiting you, to compare with the Board |
| the `sqlite3 … mode=ro` one-liner | Reads the memory access counts without being able to write |
| `git diff --no-index --stat …` | Compares the checklist with the reviewed file you sent back |

Nothing here costs money or calls a model. The only file written is the `_reviewed.md` in D4/D5.
