# Captures filters and three UI fixes, manual tests (DASH-D1-022)

This covers four tickets:
- the Captures page's filter chips (DASH-D1-022): Assignment, Taken, Source, File type, and the
  attached issue's Project and Ticket status, kept in the address;
- long toasts wrapping inside the window (DASH-D1-039);
- the Select's text sitting on the Input's line, and a Select shrinking with `…` instead of running
  out of its place (DASH-D1-040);
- a visible keyboard focus ring on every control (DASH-D1-041).

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `04-2026-10-17_captures-filters-ui-manual-tests_reviewed.md`. These tickets close only on your
marks.

**What this changes.** Section A makes four throwaway captures from one screenshot. Section C
attaches one of them to an issue. Section G undoes both: it detaches the capture, moves the four
captures and the screenshot to your desktop Trash, and removes a scratch folder. If you have no
issue to attach to, C1 makes one throwaway bug ticket, and G closes it as Won't fix. Nothing else
is written.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). E2 quotes Area's new placeholder `e.g. Captures` and says its hint line does not count.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099. C2's assign select now reads the issue's id and title, since the Captures card's select labels an attached issue `<ID> · <title>` (DASH-D1-009 fix 7d9383b); P1 asks for db7a099; Covers names the Issues editor and the F3 to F5 row files; the long watched-folder path limit is gone from Known limits (DASH-D1-042, fixed in 631359b and covered by checklist 05).
**Covers:** web/src/captures, web/src/styles/focus.css, web/src/shell/toast.tsx, web/src/components/forms, web/src/issues/IssueEditor.tsx, web/src/issues/IssuesScreen.tsx, web/src/screens/MemoryScreen.tsx, web/src/checklist/ChecklistList.tsx, server/captures.py, server/routes/captures.py
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.** Keep this checklist open in the runner in your first tab and mark it there. Do
every step in a **second tab** (P3). "The address" means that tab's address bar; the browser may
hide the `http://` part.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [x] **P2. The dashboard is restarted, so its server and pages are the same version.** The server
      now records how each capture came in, so it must be the new one. In the terminal where
      `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `already running on http://127.0.0.1:4317` (the old server is still up: stop it in
      its own terminal first), or an error. Paste the output.
- [x] **P3. A second tab on Captures.** Open a new browser tab, paste this into its address bar and
      press Enter:
      ```
      http://127.0.0.1:4317/review/captures
      ```
      Pass: `READY. LOAD "CAPTURES",8,1` at the top, `SERVER LINKED` in the side bar's footer, and
      a `FILTERS` button beside the `Newest first` select in the dashed banner. There is no
      `Show` select any more.
      <!-- src: web/src/captures/CapturesScreen.tsx CapturesScreen TopBar crumbs, data-testid="captures-filter" "Filters", Select aria-label="Sort" -->
      Fail: `NOT LINKED`, or a `Show` select with `All` / `Unassigned` is still there (the page is
      the old build). Paste what the banner shows.

---

## A. Four throwaway captures, one for each way in

- [x] **A1. Open the filters and note the counts before.** Click `FILTERS`. Type the numbers
      after the dot on these chips in this step's Evidence box, as `TODAY n · WATCHED FOLDER n ·
      PASTED n · DROPPED n · DUPLICATE n`.
      Pass: a row of chip groups opens under the banner, labelled `ASSIGNMENT`, `TAKEN`, `SOURCE`,
      `FILE TYPE`, `PROJECT`, `TICKET STATUS`. Each chip reads `+ <value> · <count>`, for example
      `+ UNASSIGNED · 3`. The address is still `/review/captures`: opening the row is not a
      filter.
      <!-- src: web/src/captures/model.ts captureFilters (labels and values); web/src/screens/filters.tsx FilterRow text() "· " + count -->
      Fail: no row opens, or a group is missing. Paste the group labels you see.
      > Expected, do not report: if the issues have not loaded yet, PROJECT and TICKET STATUS read
      > `Loading issues…` instead of chips for a moment.
      > <!-- src: web/src/captures/CapturesScreen.tsx ISSUES_LOADING -->

      **Seen:**
      ```
      0 4 2 3 2
      ```
- [x] **A2. Watched folder: take a screenshot.** Press PrtSc and take a screenshot of anything.
      Within a few seconds a toast appears. Write the screenshot's name in this step's Evidence box
      Pass: a toast `<the screenshot's file name> captured`, and a new card with that name and a
      `NEW` badge.
      <!-- src: web/src/captures/CapturesProvider.tsx announce: toast(c.name + " captured"); server/captures.py Watcher.poll_once via="watched" -->
      Fail: no toast after 10 seconds. Paste the WATCHING badge's text.

      **Seen:**
      ```
      Screenshot from 2026-10-18 01-55-32.png
      ```
- [x] **A3. Pasted: paste an image.** GNOME's screenshot also put the image on the clipboard.
      Click on an empty part of the Captures page, then press Ctrl+V.
      Pass: a toast `Pasted HH:MM:SS.png captured` (the time now), and a second new card with that
      name.
      <!-- src: web/src/captures/CapturesProvider.tsx uploadName "Pasted " + time; onPaste upload(files, "pasted") -->
      Fail: nothing happens. Right-click the A2 card's picture, choose `Copy image`, and press
      Ctrl+V again. If that also does nothing, paste what you see.
- [x] **A4. Dropped: drag a file in from the Files app.** This copies your A2 screenshot to a
      scratch folder under a very long name (used again in E3), then opens that folder in Files:
      ```
      mkdir -p ~/dashboard-test && cp "$(ls -t ~/Pictures/Screenshots/*.png | head -1)" ~/dashboard-test/"$(printf 'long-name-%.0s' {1..12})screenshot.png" && ls ~/dashboard-test && xdg-open ~/dashboard-test
      ```
      Drag the file from the Files window onto the Captures page and release it.
      Pass: the command lists one name, `long-name-long-name-…screenshot.png`. After the drop, a
      toast `long-name-…screenshot.png captured` appears and a third new card with that name.
      <!-- src: web/src/captures/CapturesProvider.tsx onDrop upload(..., "dropped"); server/routes/captures.py upload_via -->
      Fail: `cp: cannot stat`, which means `~/Pictures/Screenshots` holds no PNG; paste the
      WATCHING badge's text. Or the browser opens the image instead of the dashboard taking it:
      say so.
- [x] **A5. Duplicate.** On the `Pasted HH:MM:SS.png` card from A3, press the copy icon
      (`Duplicate`).
      Pass: a toast `Duplicated as Pasted HH:MM:SS (copy).png`, and a fourth new card with that
      name.
      <!-- src: web/src/captures/CapturesScreen.tsx duplicate: toast("Duplicated as " + got.name); server/captures.py CaptureStore.duplicate via "duplicate" -->
      Fail: a danger toast. Paste it.
- [x] **A6. Each way in is counted once.** Read the chips again.
      Pass: WATCHED FOLDER, PASTED, DROPPED and DUPLICATE are each exactly 1 higher than you wrote in
      A1, and TODAY is 4 higher.
      <!-- src: server/captures.py VIAS, _filled; web/src/captures/model.ts captureFilters "via" -->
      Fail: a count that did not move, or moved by 2. Name the chip and both numbers.
      > Expected, do not report: captures stored before this update have no record of how they
      > came in. One with a screenshot path, or from before paths were recorded, counts as
      > WATCHED FOLDER; a paste, drop or duplicate from before counts as PASTED. Their files are
      > not rewritten.
      > <!-- src: server/captures.py _filled -->

---

## B. The chips: OR within a group, AND across groups, in the address

- [x] **B1. Unassigned.** In ASSIGNMENT, click `+ UNASSIGNED`.
      Pass: the address ends `/review/captures?assignment=unassigned`, the chip becomes a purple
      tag `Unassigned · N ×`, the `FILTERS` button reads `FILTERS · 1`, and every card has the `NEW`
      badge and an assign select reading `Unassigned`.
      <!-- src: web/src/captures/model.ts ASSIGNMENT_KEY, bucket raw ? "assigned" : "unassigned"; CapturesScreen.tsx "Filters · " + set -->
      Fail: the address does not change, or a card with an issue id stays. Paste the address.
- [x] **B2. OR within a group.** Click `+ ASSIGNED` as well.
      Pass: the address ends `?assignment=unassigned,assigned`, and the cards are all captures
      again (their number equals UNASSIGNED plus ASSIGNED).
      <!-- src: web/src/screens/filters.tsx applyFilters, toggledValue keeps the table's order -->
      Fail: fewer cards. Paste the address. Then remove both tags with their `×`.
- [x] **B3. Taken today.** In TAKEN, click `+ TODAY`.
      Pass: the address ends `?taken=today`, and your four new captures from section A are among
      the cards. The number of cards equals the TODAY count.
      <!-- src: web/src/captures/model.ts takenBands (local calendar days) -->
      Fail: one of the four is missing. Paste its name.
- [x] **B4. The bands overlap on purpose.** Click `+ LAST 7 DAYS` as well.
      Pass: the LAST 7 DAYS count is at least the TODAY count. The address ends
      `?taken=today,7d`, and the number of cards equals the LAST 7 DAYS count.
      Fail: LAST 7 DAYS is smaller than TODAY. Paste both chips.
      > Expected, do not report: TODAY is also inside LAST 7 DAYS and LAST 30 DAYS, so the four
      > Taken counts add up to more than the number of captures. OLDER is everything before the
      > last 30 days.
      > <!-- src: web/src/captures/model.ts takenBands returns ["today", "7d", "30d"] for today -->
- [x] **B5. AND across groups.** In SOURCE, click `+ PASTED`.
      Pass: the address ends `?taken=today,7d&via=pasted`. Your `Pasted HH:MM:SS.png` card is
      shown; the A2 screenshot, the long-name drop and the `(copy)` card are not.
      <!-- src: web/src/screens/filters.tsx applyFilters every() across groups -->
      Fail: one of those three is still shown. Paste its name.
- [x] **B6. Reload keeps it.** Press F5.
      Pass: after the reload the address is still `/review/captures?taken=today,7d&via=pasted`,
      the chip row is open with the three tags, and the same cards are shown.
      <!-- src: web/src/captures/CapturesScreen.tsx useState(() => FILTER_KEYS.some((k) => query.has(k))) -->
      Fail: the address or the cards change, or the row is closed. Paste the address.
- [x] **B7. Back keeps it.** Click `Board` in the side bar, then the Back arrow left of
      `READY. LOAD "BOARD",8,1`.
      Pass: the address is again `/review/captures?taken=today,7d&via=pasted`, with the same cards.
      Fail: the chips are gone. Paste the address.
- [x] **B8. File type.** Remove the three tags with their `×`. In FILE TYPE, click `+ PNG`.
      Pass: the address ends `?type=png`, and the number of cards equals the PNG count. Your four
      captures from section A are among them (a screenshot is a PNG).
      <!-- src: web/src/captures/model.ts fileTypeOf -->
      Fail: one of the four is missing. Paste its name.
      > Expected, do not report: JPEG and WebP can show `· 0`. A chip with nothing to match is
      > still offered.
- [x] **B9. An old link still opens.** Paste this into the second tab's address bar and press
      Enter:
      ```
      http://127.0.0.1:4317/review/captures?filter=unassigned
      ```
      Pass: the address turns into `/review/captures?assignment=unassigned` by itself. The chip
      row is open with the tag `Unassigned · N ×`, the button reads `FILTERS · 1`, and every card
      reads `Unassigned`.
      <!-- src: web/src/captures/model.ts mapLegacyFilter; CapturesScreen.tsx navigate(..., { replace: true }) -->
      Fail: the address keeps `filter=unassigned`, or all captures are shown. Paste the address.
      Then remove the tag with its `×`.

---

## C. Project and Ticket status of the attached issue

You need one capture attached to an issue. Attaching creates nothing: it sets the capture's issue
and the issue's Screenshot field. The issue must already exist.

- [x] **C1. Attach the pasted capture to an issue.** Click `Issues` in the side bar and open an
      issue whose `Screenshot` select reads `None attached`. In that select, choose
      `Pasted HH:MM:SS.png · new` (from A3). Type the issue's id, its project and its
      Status select's text in this step's Evidence box.
      Pass: the select keeps the name, the screenshot appears below it, and no danger toast
      appears.
      <!-- src: web/src/issues/IssueEditor.tsx Screenshot options c.name + " · new", NONE_ATTACHED; on.choose saves a select at once -->
      Fail: a danger toast. Paste it.
      > If no issue has `None attached`, or you have no issues: click `New issue`, choose the
      > project `<user>_dashboard`, type the title `Checklist 04 throwaway`, choose the pasted
      > capture in `Screenshot`, and press `Save` (the line beside it reads
      > `Save creates a bug ticket in <user>_dashboard`). This is a real bug ticket; G2 closes it
      > as Won't fix. Its Status is `Open`.
      > <!-- src: web/src/issues/IssueEditor.tsx NewIssueEditor "Save creates a bug ticket in " + form.project -->

      **Seen:**
      ```
      DASH-D1-061
      ```
- [x] **C2. Project.** Click `Captures` in the side bar. If the chip row is closed, click
      `FILTERS`. In PROJECT, click the `+` chip of the project you wrote in C1.
      Pass: the address ends `?project=` followed by that project's name. The pasted capture is
      shown, and its assign select reads the issue id you wrote, then ` · ` and the issue's title
      (cut with `…` when the two run past 56 characters).
      <!-- src: web/src/captures/model.ts joinIssues, captureFilters "project" field issue_project; assignChoices, issueLabel, ISSUE_LABEL_MAX = 56 -->
      Fail: the pasted capture is not shown, or PROJECT reads `Cannot load issues: …`. Paste the
      line.
- [x] **C3. Ticket status.** In TICKET STATUS, click the `+` chip whose name matches the status you
      wrote in C1 (for example `+ OPEN`).
      Pass: the address adds `&status=` and that status's key (`open`, `in_progress`, `blocked`,
      `pending_user_verification`, `done` or `wont_fix`), and the pasted capture is still shown.
      <!-- src: web/src/issues/model.ts STATUS_LABEL; web/src/captures/model.ts "status" field issue_status -->
      Fail: it disappears. Paste the address.
- [x] **C4. AND with Source.** In SOURCE, click `+ DROPPED`.
      Pass: no card is left and the dashed note reads `NO CAPTURES MATCH THESE FILTERS`. The pasted
      capture came in by paste, not by drop.
      <!-- src: web/src/captures/CapturesScreen.tsx NONE_MATCH -->
      Fail: a card is shown. Paste its name.
- [x] **C5. A capture without an issue has no project.** Remove all tags. Click `+ UNASSIGNED`,
      then the same project chip as in C2.
      Pass: `NO CAPTURES MATCH THESE FILTERS`. An unassigned capture has no project.
      <!-- src: web/src/captures/model.ts joinIssues issue_project null without an issue -->
      Fail: a card is shown. Paste its name. Then remove all tags.

---

## D. Long toasts wrap inside the window (DASH-D1-039)

- [x] **D1. A long refused drop.** This writes a small text file with a long name ending `.png`
      into the scratch folder. The server refuses it and stores nothing.
      ```
      printf 'this is text, not an image\n' > ~/dashboard-test/"$(printf 'not-an-image-%.0s' {1..10})refused.png" && ls ~/dashboard-test
      ```
      Drag the new `not-an-image-…refused.png` from the Files window onto the Captures page.
      Pass: a toast with a red dot reads `not-an-image-…refused.png: not a PNG, JPEG or WebP image`.
      The long name breaks over several lines, the toast is no wider than about 480 px, and its
      right edge and `×` are inside the window. No card is added.
      <!-- src: web/src/shell/toast.tsx TOAST_MAX_WIDTH min(480px, calc(100vw - 280px)), overflowWrap "anywhere"; web/src/captures/CapturesProvider.tsx toast(name + ": " + message, "danger"); server/captures.py NOT_AN_IMAGE -->
      Fail: the toast runs past the window's right edge, or the text is cut off. Take a screenshot.
      > The toast stays for about 3 seconds. Drag the file in again to see it again; each refused
      > drop stores nothing.
- [x] **D2. In a narrow window.** Make the browser window narrow, about 700 px wide (drag its
      edge), then drag the same file in again.
      Pass: the toast still ends at least a finger's width (16 px) before the window's right edge,
      and its text wraps into more lines.
      <!-- src: web/src/shell/toast.tsx TOAST_MAX_WIDTH: the window width less the 264 px left offset less 16 px -->
      Fail: it reaches or crosses the right edge. Take a screenshot. Then widen the window again.

---

## E. The Select's text and width (DASH-D1-040)

- [x] **E1. Select and Input text on one line, Board.** Click `Board` in the side bar. Look at the
      toolbar's `PROJECT` select and `FILTER` field side by side.
      Pass: the bottom of the letters of `All projects` (in the select) and of `id or title` (the
      field's grey hint) sit on the same horizontal line.
      <!-- src: web/src/components/forms/Select.css .spx-select select line-height:36px (the Input's text is centred in its 36 px box) -->
      Fail: the select's text sits higher than the field's. Take a screenshot.
- [x] **E2. Same in the Issues editor.** Click `Issues` in the side bar, then `New issue`. Look at
      the `SEVERITY`, `AREA`, `STATUS` row.
      Pass: `minor` (Severity), `e.g. Captures` (Area's grey placeholder) and `Open` (Status) sit on
      one line. The Area hint line under the field does not count.
      <!-- src: web/src/issues/model.ts emptyDraft severity "minor"; web/src/issues/IssueEditor.tsx AREA_PLACEHOLDER "e.g. Captures", AREA_HINT -->
      Fail: the two selects' text is higher than the Area hint. Take a screenshot.
      > Expected, do not report: Status is greyed out on a new issue, because a new issue is
      > always Open.
- [x] **E3. A Select shrinks instead of running out.** Still in the New issue form, open the
      `Screenshot` select and choose the very long `long-name-long-name-…screenshot.png · new` (from
      A4). Nothing is saved: a new issue is saved only by `Save`.
      Pass: the select shows the start of the name ending in `…`, its down-arrow stays visible
      inside the editor, the `ADD PIN` button is fully visible beside it or below it, and the
      editor has no sideways scrollbar.
      <!-- src: web/src/components/forms/Select.css .spx-select select width:100%; min-width:0; text-overflow:ellipsis; Input.css .spx-field min-width:0 -->
      Fail: the select runs past the editor's right edge, or a sideways scrollbar appears. Take a
      screenshot. Then choose `None attached` again, so the form's draft (kept in this browser
      until the next `New issue`) holds no screenshot that G3 deletes, and close the form with
      its `×`.

---

## F. The keyboard focus ring (DASH-D1-041)

The ring is a 2 px bright green outline. On buttons, chips and fields it sits 2 px outside the
control. On a full-width row in a scrolling list (Memory, Checklists, Issues) and on the side bar
and tabs it sits just inside the edge, so the list cannot cut it off.

- [x] **F1. Captures: badge, button, chips, cards.** Click `Captures` in the side bar, then click
      on an empty part of the page and press Tab repeatedly.
      Pass: each control that gets the focus shows the green ring: the `WATCHING …` badge, the
      `FILTERS` button, the `Newest first` select (the ring goes round its box), every `+` chip
      and `×`, and each card's copy and trash icons and its assign select. The side bar items, when
      reached, have the ring just inside their edge.
      <!-- src: web/src/styles/focus.css :focus-visible{outline:2px solid var(--focus-ring)!important;outline-offset:2px!important}; Select.css .spx-select:has(select:focus-visible) -->
      Fail: a control gets the focus with no ring (you see nothing move). Name the control.
- [x] **F2. A mouse click draws no ring on a button.** Click `FILTERS` with the mouse twice (it
      closes and opens the row).
      Pass: no green ring around `FILTERS` after the clicks. Press Tab once: the ring appears on
      the next control.
      <!-- src: web/src/styles/focus.css: :focus-visible only, no plain :focus rule -->
      Fail: a ring stays around `FILTERS` after the mouse click. Take a screenshot.
      > Expected, do not report: a mouse click on a **select** or a **text field** does show the
      > ring. That is Chrome's own rule: it treats any control you can type into as keyboard
      > focus.
- [x] **F3. Memory rows: the ring inside the row.** Click `Memory` in the side bar and press Tab
      until a memory row has the focus (the side bar and the toolbar come first).
      Pass: the focused row has a green ring on all four sides, just inside its edges, and nothing
      of it is cut off.
      <!-- src: web/src/styles/focus.css [data-focus="inset"]:focus-visible{outline-offset:-2px!important}; web/src/screens/MemoryScreen.tsx MemoryRow data-focus="inset" -->
      Fail: only two horizontal lines show (the sides are cut off), or no ring. Take a screenshot.
- [x] **F4. Checklists rows.** Click `Checklists` in the side bar and press Tab until a checklist
      row has the focus.
      Pass: a green ring on all four sides, just inside the row.
      <!-- src: web/src/checklist/ChecklistList.tsx ChecklistRow data-focus="inset" -->
      Fail: no ring, or a side is cut off. Take a screenshot.
- [x] **F5. Issues rows.** Click `Issues` in the side bar and press Tab until an issue row in the
      list has the focus.
      Pass: a green ring on all four sides, just inside the row.
      <!-- src: web/src/issues/IssuesScreen.tsx IssueRow data-focus="inset" -->
      Fail: only two horizontal lines show, or no ring. Take a screenshot.

---

## G. Clean up

- [x] **G1. Detach the capture.** Click `Issues`, open the issue from C1, and in `Screenshot`
      choose `None attached`.
      Pass: the select reads `None attached` and the screenshot disappears. On Captures, the pasted
      card's select reads `Unassigned` again.
      <!-- src: web/src/issues/IssueEditor.tsx pick("") -> capture null, pins [] -->
      Fail: a danger toast. Paste it.
- [x] **G2. Only if C1 made a throwaway issue: close it.** In that issue's `Status` select choose
      `Won't fix...`. The dialog reads `Why will this not be fixed? The reason is kept in the ticket's
      notes.`; type `throwaway for checklist 04` and press `Won't fix`.
      Pass: the dialog closes and the Status select reads `Won't fix`.
      <!-- src: web/src/issues/IssueEditor.tsx WONT_FIX_LINE, statusOptions "Won't fix..." -->
      Fail: the dialog shows a refusal. Paste it. (Skip this step and mark it if C1 used an issue
      you already had.)
- [x] **G3. Delete the four test captures.** On Captures, for each of the four cards from section A,
      press its trash icon, then `Move to trash` in the dialog.
      Pass: four toasts `<name> moved to the trash`, and the four cards are gone. For the A2
      screenshot the dialog says the original in `Pictures/Screenshots` goes to the Trash.
      <!-- src: web/src/captures/CapturesScreen.tsx deleted: toast(c.name + " moved to the trash"), DELETE_ACTION -->
      Fail: a danger toast. Paste it.
- [x] **G4. Remove the scratch folder.** Close its Files window first.
      ```
      rm -r ~/dashboard-test && ls ~/dashboard-test
      ```
      Pass: `ls: cannot access '/home/<user>/dashboard-test': No such file or directory`.
      Fail: any other line. Paste it.

---

## Known limits

- The `Loading issues…` and `Cannot load issues: …` lines in PROJECT and TICKET STATUS are not
  walked here. You can only reach them before the first issues read or while the server cannot
  read the issues; tests cover them. While they show, those two groups filter nothing, and their
  values stay in the address.
- JPEG and WebP captures, and the OLDER and LAST 30 DAYS bands, are covered by tests only. A
  screenshot is a PNG taken today.
- The checklist runner's own `Screenshot` select (on a failed step, beside `Log issue with
  screenshot`) is not walked; E3 checks the same Select rule in the Issues editor.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |
| `mkdir -p ~/dashboard-test && cp … && ls … && xdg-open ~/dashboard-test` | A4: copies your newest screenshot to a scratch folder under a long name and opens it in Files |
| `printf 'this is text, not an image\n' > ~/dashboard-test/…refused.png` | D1: writes a small text file the server will refuse |
| `rm -r ~/dashboard-test` | G4: removes the scratch folder |

No step spends money. Sections A, C and G write captures and one issue link (and one throwaway
ticket, only if C1 needs it), as the top of this file says.
