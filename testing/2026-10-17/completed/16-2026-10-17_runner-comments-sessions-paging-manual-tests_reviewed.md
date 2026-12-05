# Runner text after a comment marker, and Sessions Load more during a refresh, manual tests (DASH-D1-046, DASH-D1-049)

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `16-2026-10-17_runner-comments-sessions-paging-manual-tests_reviewed.md`. Tickets DASH-D1-046
and DASH-D1-049 close only on your marks.

This covers two fixes, both in commit 492188f:
- **DASH-D1-046, the checklist runner.** It used to hide text after an HTML comment marker that was
  written inside a code span (backticks) or a ~~~ fence. A marker in a code span is now shown as
  written; a real comment is still hidden. On checklist 01 as it stood at 3c29d40, steps D2 to D4
  were hidden behind such a marker in D1; a copy of that text now shows them (section A). Checklist
  01 itself has since been corrected and no longer holds the marker. Marks you saved before the
  update must still show (section B).
- **DASH-D1-049, the Sessions page.** A live refresh that started while Load more was loading could
  end after it and put back the shorter list, so the rows you had just added vanished until the next
  click. Such a refresh is now dropped (section C).

**What this changes.**
- Your marks on this checklist, which the runner saves as it always does.
- A1 makes a scratch folder `~/dashboard-test-046` with two files: a copy of checklist 01 as it
  stood at 3c29d40, and a probe file. Both are read in the browser only, and D1 removes the folder.
- C1 adds a network throttling profile to Chrome's developer tools. D2 switches throttling off; the
  profile stays in Chrome's settings unless you delete it.
- C2 sends Claude one message, which the brain records as it does every message.

Nothing else is written. A2 and B1 only read. Opening another checklist in the runner (B1)
writes nothing as long as you click no PASS or FAIL on it, and a file opened with Open .md (A3, A4)
is never saved.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). No step needed a change.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Covers:** web/src/checklist, web/src/sessions/usePages.ts, web/src/sessions/SessionsScreen.tsx, server/checklist_steps.py, server/paths.py, bin/<user>-dashboard
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the dashboard pages (the two scratch files, another checklist, Sessions). Open a second tab on
  the same address. In section C, tab 2 also has Chrome's developer tools open.
- The runner and the dashboard show labels, buttons and the meter in capitals. The Pass lines quote
  them as you see them.

**How this file names the comment marker.** Where a step means the opening of an HTML comment, it
says so in words ("the comment opening": less-than, exclamation mark, two hyphens). This keeps the
file readable even in a runner that still has the old rule, before P2 restarts it.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The commands below call
<user>_mind's Python by its full path. The repository has no remote, so there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy: git -C $DS branch --show-current -> develop; git log -1 --format=%h -> f572335, a descendant of 3e00210 (git merge-base --is-ancestor).
      ```
- [x] **P2. The dashboard is restarted, and you note the time.** In the terminal where
      `<user>-dashboard` runs, press Ctrl-C, then start it again with the time printed first:
      ```
      date '+restarted %Y-%m-%d %H:%M' && <user>-dashboard
      ```
      Pass: the first line is `restarted` with today's date and the time. Write it in this step's Evidence box
      Then possibly `<user>-dashboard: building the web app`, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the browser
      opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: stop it in its own terminal first), or an error. Paste the output.
      > B1 needs this time: marks saved before it were made by the old code.

      **Seen:**
      ```
      [agent] For you: the sandbox server was restarted at 2026-10-18 17:52 with python -m server on port 4406, not through bin/<user>-dashboard, so the launcher's lines were not seen. B1 below uses 17:52 as the P2 time.
      ```
- [x] **P3. Tab 1 runs the new pages.** A tab opened before P2 still runs the old pages until it
      is reloaded. Paste this into tab 1's address bar and press Enter (or press F5 if it is already
      there):
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/16-2026-10-17_runner-comments-sessions-paging-manual-tests.md
      ```
      Pass: this checklist opens with the meter `N OF 13 MARKED` in the toolbar.
      <!-- src: web/src/checklist/view.tsx RunnerToolbar (marked + " of " + total + " marked"); web/src/checklist/route.ts runnerPath -->
      Fail: `checklist not found`, or another step count. Paste what you see.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: /checklists/<user>_dashboard/2026-10-17/16-2026-10-17_runner-comments-sessions-paging-manual-tests.md opens with toolbar 0 OF 13 MARKED | 0 / 13 | SAVED | OPEN .MD ...
      ```

---

## A. Text after a comment marker in a code span (DASH-D1-046)

Checklist 01's D1 held the comment opening and `src:` in backticks, with no closing, and the old
rule hid everything from there to the next real comment, in D4. Checklist 01 has since been
corrected, so A1 takes a copy of its text as it stood at 3c29d40, the case this fix is about.

- [x] **A1. Write the two scratch files: checklist 01 at 3c29d40, and a probe.** In any terminal:
      ```
      mkdir -p ~/dashboard-test-046 && git -C /home/<user>/projects/<user>_dashboard show 3c29d40:testing/2026-10-17/01-2026-10-17_dashboard-v1-manual-tests.md > ~/dashboard-test-046/01-at-3c29d40-manual-tests.md && printf '# Comment rule probe (DASH-D1-046)\n\n- [ ] **A1. A marker in a code span.** This line shows `\074\041-- src: probe.py shown --\076` in a code box.\n- [ ] **A2. A real comment.** Before \074\041-- this is hidden --\076 after.\n- [ ] **A3. A tilde fence.** Below is a tilde fence:\n      ~~~\n      \074\041-- inside the tilde fence --\076\n      ~~~\n- [ ] **A4. An unclosed marker.** Here an unclosed \074\041-- marker is text.\n- [ ] **A5. The last step.** Still here.\n' > ~/dashboard-test-046/probe-046-manual-tests.md && ls ~/dashboard-test-046
      ```
      Pass: two lines, `01-at-3c29d40-manual-tests.md` and `probe-046-manual-tests.md`.
      Fail: `fatal:` from git, or only one name. Paste the output.
      > The `\074\041--` and `--\076` in the command are printf's codes for the comment opening and
      > closing, so this file never holds a marker of its own.

      **Seen:**
      ```
      [agent] PASS: run with the folder inside the sandbox ($SB/home/<user> not ~), git show from the sandbox copy $DS: ls printed
      01-at-3c29d40-manual-tests.md
      probe-046-manual-tests.md
      ```
- [x] **A2. The server's step parser reads the copy's steps D1 to D4 whole.** In any terminal:
      ```
      cd /home/<user>/projects/<user>_dashboard && ~/projects/<user>_mind/venv/bin/python -c "if 1:
          import os
          from server import checklist_steps
          text = open(os.path.expanduser('~/dashboard-test-046/01-at-3c29d40-manual-tests.md'), newline='').read()
          for s in checklist_steps.steps(text):
              if s['id'] in ('D1', 'D2', 'D3', 'D4'): print(s['id'], repr(s['title']))
          "
      ```
      Pass: four lines, exactly:
      ```
      D1 'Open this checklist from its ticket.'
      D2 'Mark what you have done so far.'
      D3 'Marks survive a reload.'
      D4 'Send it back.'
      ```
      <!-- src: server/checklist_steps.py steps (title: the bold title of the box line as visible_lines shows it), visible_lines (a code span is copied as written) -->
      Fail: `D2 ''`, `D3 ''` and `D4 'Then, in terminal 2:'`. That is what the code before 492188f
      printed for this text. Paste the four lines.
      > This is the parser the server uses for Rounds and Verify. A3 shows the runner's own parser
      > on the same file.

      **Seen:**
      ```
      [agent] PASS: cd $DS and the sandbox brain's venv python, on the A1 copy:
      D1 'Open this checklist from its ticket.'
      D2 'Mark what you have done so far.'
      D3 'Marks survive a reload.'
      D4 'Send it back.'
      ```
- [x] **A3. In the runner, the copy shows D1 to D4 with their titles and text.** In tab 2, open
      this checklist's address from P3. Click `OPEN .MD` in the runner's toolbar and pick
      `01-at-3c29d40-manual-tests.md` in the folder `dashboard-test-046` in your home folder.
      Pass:
      - A banner starts `Local file · read in this browser, never uploaded.` and the meter reads
        `0 OF 28 MARKED`.
      - In the step index on the left, under `D. RUN THIS CHECKLIST IN THE RUNNER`, the rows read
        `D1 Open this checklist from its ticket.`, `D2 Mark what you have done so far.`,
        `D3 Marks survive a reload.`, `D4 Send it back.`, `D5 Sending again asks before replacing.`
      - D1's card: its `PASS` row reads `this checklist renders with a ROUND 01 header, its sections
        and step cards, and no`, then a grey code box holding the comment opening and `src:`, then
        `text appears anywhere on the page.` Its `FAIL` row is there too, starting `raw`.
      - D2's card starts `In the runner, mark the prerequisite boxes`. D3's reads `Press F5.`
      - D4's card starts `Click Send back (top right of the runner).` Its `PASS` row ends
        `with a Copy button. Then, in terminal 2:`, with nothing between `Copy button.` and `Then`
        (a real comment sits there and stays hidden), and the black command box under it holds the
        `git diff --no-index --stat` command.
      <!-- src: web/src/checklist/parse.ts visibleLines (a code span is copied as written; a comment closed on its own line is removed), parseChecklist (title from the box line as shown, else the first paragraph); web/src/checklist/blocks.tsx Inline (code box), ClBlock (PASS/FAIL rows, code block); web/src/checklist/view.tsx ChecklistBody (index: id and plain(title)); web/src/checklist/local.tsx LOCAL_BANNER -->
      Fail: D2 and D3 with no title and no text, or D4 titled `Then, in terminal 2:`, or D1's Pass
      row cut off after `and no` (all three are the old rule: reload tab 2). Paste the index rows.
      > Expected, do not report: this copy's D1 Pass line says no comment-opening text appears
      > anywhere on the page, and that very line now shows one, in a code box. That contradiction is
      > why checklist 01 itself was corrected; the copy keeps the old wording on purpose.

      Click `CLOSE LOCAL FILE` when done; it goes back to this checklist.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, OPEN .MD via its file input with the copy: banner Local file · read in this browser, never uploaded. ..., meter 0 OF 28 MARKED. Index under D. RUN THIS CHECKLIST IN THE RUNNER: D1 Open this checklist from its ticket. | D2 Mark what you have done so far. | D3 Marks survive a reload. | D4 Send it back. | D5 Sending again asks before replacing. D1 PASS row: this checklist renders with a ROUND 01 header, its sections and step cards, and no [code box: <!-- src:] text appears anywhere on the page.; FAIL row starts raw. D2 starts In the runner, mark the prerequisite boxes; D3 Press F5. D4 starts Click Send back (top right of the runner).; its PASS row ends with a Copy button. Then, in terminal 2: and the command box holds cd ... && git diff --no-index --stat .... CLOSE LOCAL FILE returned to checklist 16. Screenshot .work/DASH-D1-068/evidence/16-2026-10-17_runner-comments-sessions-paging-manual-tests/A3.png
      ```
- [x] **A4. The probe in the runner: code spans and fences shown, real comments hidden.** In tab 2,
      click `OPEN .MD` again and pick `probe-046-manual-tests.md` in the same folder.
      Pass:
      - The local-file banner shows, and the meter reads `0 OF 5 MARKED`.
      - A1's card: `This line shows`, then a grey code box holding the whole comment (the comment
        opening, `src: probe.py shown`, two hyphens and greater-than), then `in a code box.`
      - A2's card: `Before after.` Nothing between the two words.
      - A3's card: `Below is a tilde fence: ~~~`, then the whole comment `inside the tilde fence`
        with its opening and closing, then `~~~`, all on one line of plain text.
      - A4's card: `Here an unclosed`, the comment opening, then `marker is text.`
      - A5's card is titled `The last step.` and reads `Still here.`
      <!-- src: web/src/checklist/parse.ts visibleLines (code span copied; ~~~ fence lines kept; a comment closed on its line removed; an unclosed opening not at the start of its line stays as text); web/src/checklist/local.tsx LOCAL_BANNER, LocalChecklist (marks in the page only); web/src/checklist/view.tsx OPEN_MD -->
      Fail: an empty code box in A1, A3 reading `Below is a tilde fence: ~~~ ~~~`, A4 stopping at
      `Here an unclosed`, or A5 with no title. Those are the old rule. Paste the cards.
      > Expected, do not report: A3 shows the ~~~ fence as plain text with its fence marks, not as a
      > black code box. That is an accepted limit of DASH-D1-046 (Known limits).

      > Expected, do not report: A2 shows one space between `Before` and `after.`; the browser
      > shows the two spaces left by the removed comment as one.

      Click `CLOSE LOCAL FILE` when done.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, probe file: local banner shown, 0 OF 5 MARKED. A1: This line shows [code box: <!-- src: probe.py shown -->] in a code box. A2: Before after. (nothing between; two spaces in the HTML). A3: Below is a tilde fence: ~~~ <!-- inside the tilde fence --> ~~~ as plain text (no code or pre element). A4: Here an unclosed <!-- marker is text. A5 titled The last step., reads Still here. Screenshot .work/DASH-D1-068/evidence/16-2026-10-17_runner-comments-sessions-paging-manual-tests/A4.png
      ```

## B. Marks saved before the update still show (DASH-D1-046)

The runner keeps a mark only on a step whose text is unchanged (each mark carries a fingerprint of
its step). The fix changed what is shown, not the text the fingerprint is taken from, so marks you
made before P2 must still be there. This section only reads: it uses marks you already have. When
this checklist was written there were none on this machine, so B1 may be skipped.

- [x] **B1. A checklist with marks from before P2 shows them all.** In any terminal:
      ```
      cd /home/<user>/projects/<user>_dashboard && ~/projects/<user>_mind/venv/bin/python -c "if 1:
          import json, time
          from pathlib import Path
          from server import paths, checklist_steps
          D = Path('data/marks')
          files = sorted(D.glob('*/*/*-manual-tests.md.json')) if D.is_dir() else []
          for f in files:
              project, date, name = f.parts[-3], f.parts[-2], f.name[:-5]
              try:
                  src = paths.resolve_checklist(project, date, name)
              except Exception as e:
                  print(project, date, name, '- checklist not found:', type(e).__name__)
                  continue
              if paths.is_completed(project, date, src):
                  print(project, date, name, '- completed, its marks file is not read')
                  continue
              m = json.loads(f.read_text())
              fps = {s['id']: s['fp'] for s in checklist_steps.steps(open(src, newline='').read())}
              said = {k: v for k, v in m.get('marks', {}).items() if v.get('state') or v.get('seen', '').strip()}
              kept = {k: v for k, v in said.items() if fps.get(k) == v.get('fp')}
              dropped = [k for k in said if k not in kept]
              marked = sum(1 for v in kept.values() if v.get('state'))
              failed = sum(1 for v in kept.values() if v.get('state') == 'fail')
              print(project, date, name)
              print('   saved', time.strftime('%Y-%m-%d %H:%M', time.localtime(m.get('saved_at', 0) / 1000)),
                    '· meter:', marked, 'of', len(fps), 'marked' + (' · %d failed' % failed if failed else ''),
                    '· dropped:', ', '.join(dropped) or 'none')
              print('   http://127.0.0.1:4317/checklists/%s/%s/%s' % (project, date, name))
          print('%d marks files' % len(files) if files else 'no marks in progress')
          "
      ```
      If it prints `no marks in progress`, or no checklist whose `saved` time is before the time you
      wrote in P2, leave this box empty, write `SKIPPED: no marks from before P2` under it, and go
      on to C1.
      Otherwise pick one checklist whose `saved` time is before P2's time, preferably one with
      `dropped: none`. Type its name and its meter line in this step's Evidence box.
      Paste its address (the line under it) into tab 2. Do not click PASS or FAIL there.
      Pass:
      - The toolbar meter reads the same as the command's `meter:`, in capitals (for example
        `7 OF 29 MARKED · 1 FAILED`).
      - With `dropped: none`, no warn banner starting `CHECKLIST CHANGED ·` is above the header.
        With dropped steps, the banner names exactly those ids.
      - In the step index, a step you marked PASS has a green dot, and one you marked FAIL a red
        dot.
      <!-- src: web/src/checklist/marks.ts stepFingerprints (box line after the box, and body lines, as stored), applySavedMarks (a mark whose fingerprint differs is dropped and named); web/src/checklist/ChecklistRunner.tsx (marks-dropped banner "Checklist changed · N marks dropped: ids"); web/src/checklist/view.tsx RunnerToolbar meter, ChecklistBody index dots; server/checklist_steps.py steps (fp, the browser's fingerprint mirrored); server/paths.py resolve_checklist, is_completed -->
      Fail: a lower count than the command printed, or a `CHECKLIST CHANGED` banner naming steps the
      command did not list as dropped. Paste the meter, the banner and the command's lines for that
      checklist.
      > Expected, do not report: this checklist (16) is in the list, with a `saved` time after P2.
      > Its marks were made on the new code, so they prove nothing here.

      > Expected, do not report: a checklist corrected in place after you marked it lists the
      > changed steps under `dropped:`. That is the runner refusing to move a mark onto changed
      > text (ruling R-D10), not this fix; the Pass is that the browser names the same ids.

      **Seen:**
      ```
      [agent] PASS: sandbox command (cd $DS) listed 7 marks files; the one saved before the 17:52 restart and still pending: 05-2026-10-17_runner-filter-toolbar-manual-tests.md, saved 2026-10-18 02:16 · meter: 3 of 29 marked · dropped: none. Opened it at sandbox port 4406 without marking: toolbar 3 OF 29 MARKED, no CHECKLIST CHANGED banner, index dots green on P1, P2, P3 (the three saved pass marks). Caveat: those marks were copied from your live data/marks, saved at 02:16, after 492188f landed, so they do not show marks made by the old code.
      ```

## C. Sessions: Load more during a live refresh (DASH-D1-049)

While a list is live, the dashboard reads every loaded page again 5 seconds after its last read
finished. The bug needed one such refresh to start while a Load more was loading and to end after
it. On a fast local machine that window lasts a few milliseconds, so it almost never happens by
hand. C1 slows tab 2's requests to 6 seconds each in Chrome's developer tools, which makes the
window seconds long, and C2 and C3 click Load more when no refresh is running, so the next refresh
starts during the Load more.

This is a race. One clean run is evidence that the fix holds, not proof. C2 and C3 ask you to
write down whether the race actually happened in your run (the Network panel shows it), so the
result says what it covers.
<!-- src: web/src/sessions/model.ts POLL_MS = 5000; web/src/sessions/usePages.ts (live re-read after POLL_MS; a re-read that read fewer pages than are now shown is dropped) -->

- [x] **C1. Slow tab 2's requests to 6 seconds.** In tab 2, open the Sessions page (left nav,
      `Sessions`) and press F12 to open the developer tools. Open the `Network` panel. In its
      throttling list (it reads `No throttling`), choose `Add…` under Custom. Add a custom profile
      named `dash6s` with Latency `6000` (leave Download and Upload empty), save it, go back to the
      `Network` panel and pick `dash6s` in the throttling list. Keep the developer tools open until
      D2.
      Pass: the throttling list reads `dash6s`, and clicking another session row takes about 6
      seconds to fill the middle column.
      Fail: no such setting, or pages still answer at once. Say what you see.
      > These are Chrome's menus, not the dashboard's, so no line here is quoted from code. Their
      > labels differ a little between Chrome versions. Throttling applies only to the tab whose
      > developer tools are open, so tab 1 stays fast.

      **Seen:**
      ```
      [agent] For you: the DevTools throttling menu is your Chrome's. For C2 and C3 the agent applied the same 6000 ms latency through the DevTools protocol (Network.emulateNetworkConditions); with it, opening a session filled the transcript after 6.4 s.
      ```
- [x] **C2. A running session's transcript keeps the rows Load more added.** This needs a session
      that is `RUNNING` (its last message is under 2 minutes old) and whose transcript has more than
      200 rows. In your Claude session, send:
      ```
      question: say ok
      ```
      As soon as Claude answers, in tab 2 pick `Last activity` in the `Sort` select and click the top
      row (your session, `RUNNING`). Click `TRANSCRIPT` if it is not open. In the Network panel's
      filter box type `events?`.
      - The transcript ends with a button `LOAD MORE · <n> LEFT`. Write n in this step's Evidence box
      - Watch the Network panel until an `events?` row finishes and none is left with `(pending)` in
        its Status column. Within 5 seconds of that, click `LOAD MORE` once, then watch both the
        button and the Network panel for 20 seconds.
      Pass:
      - The button reads `LOADING…`. An `events?` row ending `limit=200&offset=200` appears (your
        Load more) and, before it finishes, one ending `limit=200&offset=0` (the live refresh). Did
        the `offset=0` row start before the `offset=200` row finished? Write yes or no in this step's Evidence box
      - When the `offset=200` row finishes, the button reads `LOAD MORE · <about n − 200> LEFT`.
      - When the `offset=0` row finishes (up to 5 seconds after the `offset=200` one), the button
        still reads about n − 200. The rows you added are still there.
      - About 5 seconds after that, the next refresh reads both pages (`offset=0`, then
        `offset=200`), and the button still reads about n − 200.
      <!-- src: web/src/sessions/SessionsScreen.tsx LoadMore ("Load more · " + (total - shown) + " left", "Loading…"), TranscriptTab (live = detail status running); web/src/sessions/model.ts EVENTS_PAGE = 200, eventsPath (limit, offset); web/src/sessions/usePages.ts loadMore (offset = rows loaded), live re-read; server/routes/sessions.py RUNNING_S = 120 -->
      Fail: when the `offset=0` row finishes, the button jumps back up to about n. That is the bug:
      the added rows vanished. Paste the two numbers.
      > Expected, do not report: the number after Load more can be a few above n − 200. Rows your
      > session adds raise the total.

      > If you wrote `no` above, the race did not happen in this run (you clicked after the next
      > refresh had begun). Click `LOAD MORE` again the same way, within 5 seconds of a refresh
      > finishing. If no `events?` row ending `offset=0` ever appears, the
      > session went `DONE` (2 minutes since its last message) and the transcript is no longer
      > refreshed: send Claude another message and start C2 again. If your session's transcript has
      > no `LOAD MORE` button, it is under 200 rows: write `skipped: under 200 rows` and do C3.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, 6 s latency via CDP. Rig: the sandbox history is static, so the sandbox copy's sessions.last_message_at of 3569fbbe (1186 rows) was set 1 hour ahead to make it RUNNING, and restored afterwards. n = 986 (LOAD MORE · 986 LEFT). Clicked 0.3 s after an events? read finished: LOADING…; offset=200 ran 0.0 to 6.0 s, the refresh offset=0 started at 4.7 s, before it finished: yes. At 6 s LOAD MORE · 786 LEFT, 400 rows; after offset=0 finished (10.7 s) still 786 left and 400 rows; next refresh read offset=0 (15.7 to 21.7 s) then offset=200, still 786 left.
      ```
- [x] **C3. The session list keeps the rows Load more added.** The session list is refreshed all
      the time, running sessions or not. In tab 2, press Back to the list, pick `Started` in the
      `Sort` select and scroll to the bottom of the list column. Change the Network panel's filter
      box to `sessions?`.
      - Write the 8-character id of the last row (faint, at its top left) in this step's Evidence box
      - Watch the Network panel until a `sessions?` row ending `offset=0` finishes and none is left
        with `(pending)`. Within 5 seconds of that, click `LOAD MORE` once and watch for 20 seconds.
      Pass:
      - A `sessions?…&limit=50&offset=50` row appears (your Load more) and, before it finishes, a
        `sessions?…&limit=50&offset=0` row (the refresh). Did the `offset=0` row start before the
        `offset=50` row finished? Write yes or no in this step's Evidence box
      - When the `offset=50` row finishes, 50 more rows show below the row you noted.
      - When the `offset=0` row finishes (up to 5 seconds after the `offset=50` one), those rows are
        still there: the row you noted is not the last one, and `LOAD MORE` is further down.
      <!-- src: web/src/sessions/SessionsScreen.tsx (session list: usePages live true, "Load more", "Loading…"); web/src/sessions/model.ts PAGE_SIZE = 50, sessionsPath (tz, limit, offset last) -->
      Fail: when the `offset=0` row finishes, the list ends at the row you noted again, with
      `LOAD MORE` under it. Paste what you saw.
      > Expected, do not report: `sessions?limit=1` rows keep appearing. That is the left
      > nav's Sessions count, not the list; ignore them.

      > If you wrote `no`, click `LOAD MORE` again the same way.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, 6 s latency via CDP, sort Started: 50 rows, last row 34ef20bc. Clicked right after a sessions? read finished: offset=50 ran 0.0 to 6.0 s, the refresh limit=50&offset=0 started at 5.0 s, before it finished: yes. At 6 s 100 rows, last db504fae, LOAD MORE further down; after offset=0 finished (11.0 s) still 100 rows with db504fae last, through 25 s.
      ```

## D. Clean up

- [x] **D1. Remove the probe folder.**
      ```
      rm -r ~/dashboard-test-046 && test ! -e ~/dashboard-test-046 && echo "probe folder removed"
      ```
      Pass: `probe folder removed`.
      Fail: `No such file or directory` from `rm` (A1 did not run), or no line. Paste it.

      **Seen:**
      ```
      [agent] PASS: in the sandbox: rm -r $SB/home/<user> && test ! -e ... && echo -> probe folder removed. (~/dashboard-test-046 was never created.) A live run of A1 needs its own D1.
      ```
- [x] **D2. Switch the throttling off.** In tab 2's Network panel, pick `No throttling` in the
      throttling list, then close the developer tools (F12).
      Pass: clicking a session row fills the middle column at once again.
      Fail: pages stay slow. Say what the throttling list reads.
      > The `dash6s` profile stays in Chrome's settings. Delete it there if you like; it does
      > nothing unless picked.

      **Seen:**
      ```
      [agent] For you: your Chrome's DevTools setting. The agent's CDP throttle was set back to 0; then opening a session filled the details in 0.1 s.
      ```

---

## Known limits

- Accepted limit (DASH-D1-046 F1): In a checklist step, a ~~~ code block shows as plain text with its
  fence marks instead of as a code block.
- Accepted limit (DASH-D1-046 F2): In a checklist step, an HTML comment indented four or more spaces
  that runs across a blank line is shown as text instead of hidden.
- A code span written with two backticks on each side shows in pieces. That predates this fix and
  has its own ticket, DASH-D1-051. Its text is now shown instead of hidden.
- B1 needs marks saved before P2. When this checklist was written there were none on this machine
  (no `data/marks` folder), so B1 may be skipped. The automated comparison over 202 real checklists
  (4074 steps) found no step id or fingerprint changed.
- C2 and C3 are races made likely by a 6-second throttle. A clean run is evidence, not proof; the
  yes/no answers say whether the race happened in your run. The automated tests in
  `web/src/sessions/usePages.test.tsx` hold the Load more open and check both orders of events.
- The Tool calls tab of a running session uses the same paging code as the transcript and is not
  stepped here.
- The Docs reader uses the same comment rule; it is not covered here. Checklist 11's note that
  calls DASH-D1-046 open predates this fix.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard folder's branch and commit (P1). Reads only. |
| `date '+restarted %Y-%m-%d %H:%M' && <user>-dashboard` | Prints the time, then starts the dashboard and opens the browser (P2). It may build the web app first. |
| `mkdir -p ~/dashboard-test-046 && git -C … show 3c29d40:… > … && printf … > …` | Writes the copy of checklist 01 at 3c29d40 and the 10-line probe file (A1). Reads the repository's history; writes only into `~/dashboard-test-046`. |
| `~/projects/<user>_mind/venv/bin/python -c "… checklist_steps.steps …"` | Runs the server's step parser on that copy and prints D1 to D4's titles (A2). Reads only. |
| `~/projects/<user>_mind/venv/bin/python -c "… data/marks …"` | Lists your marks in progress with the meter each checklist should show (B1). Reads `data/marks/`, the checklists and projects.yaml only. |
| `question: say ok` (to Claude) | Makes your session `RUNNING` for 2 minutes (C2). One message, recorded by the brain as usual. |
| Chrome developer tools, Network panel throttling | Slows tab 2's requests to 6 seconds (C1); switched off in D2. |
| `rm -r ~/dashboard-test-046` | Removes the probe folder (D1). |

No step spends money or pushes anything.
