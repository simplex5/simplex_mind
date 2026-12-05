# Board ticket size — manual tests (DASH-D1-079)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-04_board-ticket-size-manual-tests_reviewed.md`. Ticket DASH-D1-079 closes only on your marks.

**Verified against:** a49856ae0207aaa6a80edd9ea8b2aa2255b16464
**Covers:** web/src/screens/BoardScreen.tsx, web/src/api/types.ts, server/routes/tickets.py, web/dist
**Branch under test:** develop of <user>_dashboard (`/home/<user>/projects/<user>_dashboard`). This check is
only valid on a checkout that carries the code: a different branch runs different code.

**What it checks:** <user>_mind's tickets now carry a size (S, M or L, or none; brain SIMP-D1-200). The Board
shows it on the card (`Size M`) and as a badge in the ticket panel, and has a Size filter (S, M, L, none) kept in
the address bar. Today three tickets carry a size: SIMP-D1-200 (L), SIMP-D1-202 (M) and DASH-D1-079 (M); no
ticket is S yet. If you size more tickets before you run this, they show up too (expected, do not report).

**Nothing here touches your live dashboard or writes any ticket or memory.** A1 copies the dashboard code at
`a49856a` (with its built `web/dist`) into `/tmp/dash-d1-079-sandbox` and starts it on port 4479 with its own
token; your own dashboard on 4317 keeps running as it is. The copy reads your real brain data through the brain's
read functions, as every dashboard read does. C1 stops it and removes the folder.

Each step runs on its own in a fresh terminal: its block starts with `(` and sets everything it uses. Copy each
block with the runner's **Copy command** button. Inside a Claude session put `!` before it.

## Prerequisites

- [x] **P1. The checkout carries the code under test.** (Linux; there is no venv to activate: every block names
      <user>_mind's venv Python in full.)
      ```
      ( cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git merge-base --is-ancestor a49856a HEAD && echo "OK has a49856a" || echo "FAIL a49856a not in this checkout" )
      ```
      Pass: two lines, `develop` and `OK has a49856a`.
      Fail: another branch name, or `FAIL a49856a not in this checkout` (run `git pull` in that folder first).

      **Seen:**
      ```
      [agent] PASS: develop / OK has a49856a
      ```

---

## A. The tests and the server's answer

- [x] **A1. The size tests pass.** Runs the new server test and the new Board tests only.
      ```
      ( cd /home/<user>/projects/<user>_dashboard && /home/<user>/projects/<user>_mind/venv/bin/python -m pytest server/tests/test_read_api.py -k size_passes_through 2>&1 | tail -1
        [ -s "$HOME/.nvm/nvm.sh" ] && . "$HOME/.nvm/nvm.sh"; cd web && NO_COLOR=1 npx vitest run src/screens/boardDrag.test.tsx -t "Board ticket size" 2>&1 | grep -E "Tests +[0-9]" )
      ```
      Pass: a line `2 passed, 90 deselected in …` (the one size test runs twice, on the combined and on the split memory layout), then the line
      `Tests  4 passed | 24 skipped (28)`. <!-- src: server/tests/test_read_api.py test_a_tickets_size_passes_through_as_the_brain_stored_it; web/src/screens/boardDrag.test.tsx describe "Board ticket size (DASH-D1-079)" -->
      Fail: `failed` in either line, or `npx: command not found` (no Node v22 through nvm in `~/.nvm`).

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): 2 passed, 90 deselected in 3.87s / Tests  4 passed | 24 skipped (28). Corrected: -k size_passes_through (plain size matched a second test), NO_COLOR=1 so the Tests line greps, nvm sourced so npx is found in a fresh terminal, Pass line names the two layout runs.
      ```

- [x] **A2. Make the sandbox and start it on port 4479.**
      ```
      ( SB=/tmp/dash-d1-079-sandbox; PY=/home/<user>/projects/<user>_mind/venv/bin/python; PORT=4479
        if (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null; then echo "FAIL port $PORT is in use: run C1 first"; exit 1; fi
        rm -rf "${SB:?}" && mkdir -p "$SB/dash" || exit 1
        git -C /home/<user>/projects/<user>_dashboard archive a49856a | tar -x -C "$SB/dash" || exit 1
        cd "$SB/dash" || exit 1
        nohup "$PY" -m server --port $PORT > "$SB/server.log" 2>&1 < /dev/null &
        echo $! > "$SB/pid"; sleep 3; grep -m1 '<user>_dashboard: http' "$SB/server.log" || { echo "FAIL server did not start:"; cat "$SB/server.log"; } )
      ```
      Pass: one line `<user>_dashboard: http://127.0.0.1:4479/#token=` followed by a long token. <!-- src: server/__main__.py start_line -->
      Fail: `FAIL port 4479 is in use`, or `FAIL server did not start:` with the server's message under it.
      Keep that address: B1 opens it. Run this step even when it already shows the agent's mark: the agent's
      own sandbox was stopped and removed by its C1, so section B needs yours.

      **Seen:**
      ```
      [agent] PASS: <user>_dashboard: http://127.0.0.1:4479/#token=... (one line). Run it again yourself for section B: the agent's sandbox was removed in its C1.
      ```

- [x] **A3. The server hands the size through.** Reads the sandbox's token and asks `GET /api/tickets` (every
      project) and `GET /api/tickets/DASH-D1-079`.
      ```
      ( SB=/tmp/dash-d1-079-sandbox; PY=/home/<user>/projects/<user>_mind/venv/bin/python
        T=$(cat "$SB/dash/data/token") || { echo "FAIL no sandbox token: run A2"; exit 1; }
        curl -s -H "X-SM-Token: $T" "http://127.0.0.1:4479/api/tickets" | "$PY" -c 'import json,sys
      d=json.load(sys.stdin)["tickets"]
      for t in sorted((t for t in d if t.get("size")), key=lambda t: t["id"]): print(t["id"], t["size"])
      print("unsized:", sum(1 for t in d if t.get("size") is None))'
        curl -s -H "X-SM-Token: $T" "http://127.0.0.1:4479/api/tickets/DASH-D1-079" | "$PY" -c 'import json,sys; print("detail:", json.load(sys.stdin).get("size"))' )
      ```
      Pass: these lines (the unsized count is a large number, several hundred):
      ```
      DASH-D1-079 M
      SIMP-D1-200 L
      SIMP-D1-202 M
      unsized: N
      detail: M
      ```
      Fail: no sized lines, `detail: None`, or a curl error. Paste the output.

      **Seen:**
      ```
      [agent] PASS: DASH-D1-079 M / SIMP-D1-200 L / SIMP-D1-202 M / unsized: 1048 / detail: M
      ```

---

## B. The Board in the browser

- [x] **B1. A sized card shows its size; an unsized one does not.** Open the address A2 printed (the whole line
      after `<user>_dashboard: `) and click **Board** in the left nav. In the **Filter** box type `DASH-D1-079`.
      Pass: one card, DASH-D1-079; its second grey row (under the project and origin row) reads
      `improvement` … `UF` … `Size M`. <!-- src: web/src/screens/BoardScreen.tsx CardFace meta-size -->
      Then change the Filter text to `DASH-D1-076`. Pass: that card's second row has no `Size` word.
      Fail: no `Size M` on DASH-D1-079, or a `Size` word on DASH-D1-076.

      **Seen:**
      ```
      [agent] PASS: headless Chrome on /board?q=DASH-D1-079: one card with meta-size 'Size M'; /board?q=DASH-D1-076: its card with no meta-size.
      ```

- [x] **B2. The ticket panel has a Size badge.** Type `DASH-D1-079` in the Filter box again and click the card.
      Pass: the panel on the right shows, under the title, a row of badges ending with `IMPROVEMENT` and `SIZE M`
      (badges show their text in capitals). <!-- src: BoardScreen.tsx TicketPanel panel-size -->
      Then close the panel, type `DASH-D1-076` and click that card. Pass: its badge row has no `SIZE` badge.
      Fail: no `SIZE M` badge on DASH-D1-079, or one on DASH-D1-076.

      **Seen:**
      ```
      [agent] PASS: headless Chrome on /board?ticket=DASH-D1-079: panel-size badge 'Size M'; /board?ticket=DASH-D1-076: panel with no size badge.
      ```

- [x] **B3. The Size filter.** Empty the Filter box. In the filter row under the toolbar find the group
      `SIZE` with `+ S`, `+ M`, `+ L`, `+ none`. Click `+ L`.
      Pass: only the SIMP-D1-200 card is left on the Board, and the address bar now holds `size=L`.
      Then click `+ M`. Pass: three cards, SIMP-D1-200, SIMP-D1-202 and DASH-D1-079, and the address bar holds
      `size=L%2CM` (the comma is shown as `%2C`, expected, do not report). <!-- src: BoardScreen.tsx BOARD_FILTERS size -->
      Fail: other cards stay, no card is left, or the address bar does not change.

      **Seen:**
      ```
      [agent] For you: the clicks. Checked by address: /board?size=L leaves only SIMP-D1-200 (Size L); /board?size=L%2CM leaves DASH-D1-079, SIMP-D1-200, SIMP-D1-202 (one Size L, two Size M).
      ```

- [x] **B4. The filter survives reload and Back.** With L and M chosen, press F5. Then click **Goals** in the
      left nav, and press the browser's Back button.
      Pass: after F5 and after Back the same three cards are shown and the `L` and `M` chips are still chosen.
      Fail: the chips are cleared, or more cards appear.

- [x] **B5. none, and Clear all.** Remove the `L` and `M` chips with their x, then click `+ none`.
      Pass: the three sized cards are gone and the other cards are back (DASH-D1-076 among them). Then click
      **Clear all** at the end of the filter row. Pass: every card is back and `size=` is gone from the address bar.
      Fail: a sized card stays under `none`, or Clear all leaves the `none` chip chosen.

      **Seen:**
      ```
      [agent] For you: the clicks and Clear all. Checked by address: /board?size=none shows no sized card and no Size word, DASH-D1-076 is there.
      ```

---

## C. Clean up

- [x] **C1. Stop the sandbox server and remove the folder.** Run it when you are done with section B, even when
      it already shows the agent's mark.
      ```
      ( SB=/tmp/dash-d1-079-sandbox; [ -f "$SB/pid" ] && kill "$(cat "$SB/pid")" 2>/dev/null; sleep 1
        rm -rf "${SB:?}"; if (exec 3<>/dev/tcp/127.0.0.1/4479) 2>/dev/null; then echo "FAIL port 4479 still answers"; else echo "OK sandbox stopped and removed"; fi )
      ```
      Pass: `OK sandbox stopped and removed`.
      Fail: `FAIL port 4479 still answers` (a server from an earlier A2 whose pid file is gone; find it with
      `ss -ltnp | grep 4479`).

      **Seen:**
      ```
      [agent] PASS: OK sandbox stopped and removed. Run it again after your section B.
      ```

---

## Known limits

- Setting a size from the dashboard is not built: the Board's drag still changes only the status. A size is set
  with `<user> ticket update --id <ID> --size S|M|L`.
- The Goals and Rounds screens do not show the size; only the Board does.
- A Board profile saving the Size chips is covered by the web tests (`boardProfiles.test.tsx`), not by a step here.
- No ticket is size S today, so the `S` chip is seen but not tried against a real S ticket (the web tests cover it).

## Dev command appendix

| Command | What it does |
|---|---|
| `git merge-base --is-ancestor a49856a HEAD` | Checks the checkout carries the code under test |
| `venv/bin/python -m pytest server/tests/test_read_api.py -k size_passes_through` | Runs the size server test (temporary databases only) |
| `npx vitest run src/screens/boardDrag.test.tsx -t "Board ticket size"` | Runs the four Board size web tests |
| `git archive a49856a \| tar -x` | Copies the code at that commit into the sandbox folder |
| `python -m server --port 4479` | Starts the sandbox dashboard on port 4479 |
| `curl -H "X-SM-Token: …" http://127.0.0.1:4479/api/tickets` | Reads the tickets the sandbox serves |
| `kill …; rm -rf /tmp/dash-d1-079-sandbox` | Stops the sandbox and removes it |

Nothing here writes a ticket, a memory or a live file. No model call, no push.
