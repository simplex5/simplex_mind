# Issues page: Save, required fields, Area, dropping a screenshot, the list at half width, manual tests (DASH-D1-059, DASH-D1-060, DASH-D1-057, DASH-D1-058)

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `19-2026-10-17_issues-save-drop-compact-manual-tests_reviewed.md`. DASH-D1-057, 058, 059
and 060 close only on your marks.

This covers four of your reports on the Issues page:
- **DASH-D1-059.** Save on a new issue is always clickable. Project and Title are marked with a star
  because a ticket cannot exist without them; pressing Save with one empty says which (section A).
- **DASH-D1-060.** The Area field says what goes in it (section B).
- **DASH-D1-057.** Dropping a picture on the page while an issue is open attaches it to that issue,
  shows where it will land while you drag, and says so after. Dropping onto an issue that already has
  a screenshot asks before replacing it (section C).
- **DASH-D1-058.** In a half-width window, the issue list stays beside the issue you are writing, in
  a narrow column you can hide (section D).

**What this changes. Read this before you start.**
- **One real bug ticket.** C5 saves a throwaway issue `CL19 test issue` in `<user>_dashboard`'s
  tickets, reported by you. It shows on the Board until E1 closes it as Won't fix.
- **A scratch folder** `~/dashboard-test-19` with two copied pictures (C1). C2 and C5 drop them, so
  each becomes a capture in the dashboard; E2 moves those captures to your desktop Trash and removes
  the folder.
- **One setting** in this browser's storage: whether the narrow issue list is hidden (D4).
- Your marks on this checklist, which the runner saves as always. Nothing else is written.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Covers:** web/src/issues/IssueEditor.tsx, web/src/issues/IssuesScreen.tsx, web/src/issues/model.ts, web/src/captures/CapturesProvider.tsx, web/src/components/forms/Input.tsx, web/src/components/forms/Select.tsx, web/src/router.tsx
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the Issues page (P4). Sections A to E happen there. Do not mark this checklist in tab 2.
- The dashboard shows labels and buttons in capitals. The Pass lines quote them as you see them.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote, so
there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped as briefed): git -C $DS branch --show-current -> develop; git log -1 --format=%h -> f572335, which carries 3e00210 (git merge-base --is-ancestor 3e00210 HEAD -> true).
      ```
- [x] **P2. The dashboard is restarted, so its server and pages are the new build.** In the
      terminal where `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the browser
      opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser` (the
      old server is still up: stop it in its own terminal first), or an error. Paste the output.

      **Seen:**
      ```
      [agent] For you: the sandbox ran npm run build and its own server on port 4407 (health {"ok": true}); restarting your own <user>-dashboard is yours.
      ```
- [x] **P3. Tab 1: this checklist in the new pages.** Paste this into the address bar and press
      Enter (or press F5 if it is already there):
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/19-2026-10-17_issues-save-drop-compact-manual-tests.md
      ```
      Pass: this checklist in the runner.
      Fail: an error line in place of the checklist. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: the runner at /checklists/<user>_dashboard/2026-10-17/19-2026-10-17_issues-save-drop-compact-manual-tests.md read "0 OF 23 MARKED | 0 / 23 | SAVED | OPEN .MD | ... SEND BACK".
      ```
- [x] **P4. Tab 2: the Issues page, full width.** Open a new tab, keep the browser window
      maximised, paste this and press Enter:
      ```
      http://127.0.0.1:4317/review/issues
      ```
      Pass: the Issues page, with the issue list on the left and `+ NEW ISSUE` in the top bar.
      Fail: an error, or another page. Paste what you see.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: /review/issues showed the issue list on the left (179 issues) and "+ NEW ISSUE" in the top bar. Screenshot evidence/19-2026-10-17_issues-save-drop-compact-manual-tests/A2.png shows both.
      ```

## A. Save is always clickable; Project and Title are required (DASH-D1-059)

- [x] **A1. The empty form.** In tab 2 click `+ NEW ISSUE` in the top bar.
      Pass:
      - The labels read `PROJECT *` and `TITLE *`: a star after each.
      - `SAVE` under the fields is not greyed.
      - Beside it the line reads `FIELDS MARKED * ARE REQUIRED`.
      <!-- src: web/src/issues/IssueEditor.tsx REQUIRED_LINE, Select/Input required (RequiredMark "*"), Save disabled only while saving -->
      Fail: `SAVE` is greyed, or no star. Say which.
      > If the form opens holding text from an earlier unsaved new issue (the form keeps a draft
      > in this browser until Save), set Project back to `Choose a project` and empty Title first.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: after + NEW ISSUE the form's labels read "PROJECT*" and "TITLE*" (plus a screen-reader-only "(REQUIRED)"), Project "Choose a project", Title empty; SAVE disabled=false; save line "FIELDS MARKED * ARE REQUIRED". Grey or not by eye is yours.
      ```
- [x] **A2. Save with the form empty.** Press `SAVE`.
      Pass:
      - Nothing is saved: the form stays `NEW ISSUE`.
      - A red line `REQUIRED: CHOOSE A PROJECT` under Project and `REQUIRED: WRITE A TITLE` under
        Title.
      - The cursor jumps to the first empty one.
      <!-- src: web/src/issues/IssueEditor.tsx PROJECT_REQUIRED, TITLE_REQUIRED, save() (no request while one is empty, focus the first) -->
      Fail: a ticket is created, nothing happens, or no red line. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: SAVE on the empty form: label stays "NEW ISSUE", lines "REQUIRED: CHOOSE A PROJECT" under Project and "REQUIRED: WRITE A TITLE" under Title, focus moved to SELECT Project, no toast, no ticket. Screenshot evidence/19-2026-10-17_issues-save-drop-compact-manual-tests/A2.png (the lines show red).
      ```
- [x] **A3. A filled field clears its line.** Choose `<user>_dashboard` in Project, then type `CL19 test issue` in Title.
      Pass: each red line goes as soon as its field is filled, and the line beside Save now reads
      `SAVE CREATES A BUG TICKET IN <user>_dashboard`.
      <!-- src: web/src/issues/IssueEditor.tsx ready ? "Save creates a bug ticket in " + form.project : REQUIRED_LINE -->
      Fail: a red line stays after its field is filled. Paste it.
      > Do not press Save yet. Section C attaches a picture first.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: after choosing <user>_dashboard only "REQUIRED: WRITE A TITLE" remained; after typing "CL19 test issue" no REQUIRED line remained and the save line read "SAVE CREATES A BUG TICKET IN SIMPLEX_DASHBOARD".
      ```

## B. The Area field says what goes in it (DASH-D1-060)

- [x] **B1. Area's hint.** Look at the `AREA` field in the same form.
      Pass: its grey placeholder reads `e.g. Captures`, and a grey line under it reads
      `Optional · the part of the app the problem is in, e.g. Captures, Board, Checklist runner. Used to group and filter issues.`
      <!-- src: web/src/issues/IssueEditor.tsx AREA_PLACEHOLDER, AREA_HINT -->
      Fail: the old `e.g. Pass panel`, or no line under the field. Paste what it says.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: Area placeholder "e.g. Captures"; line under it "Optional · the part of the app the problem is in, e.g. Captures, Board, Checklist runner. Used to group and filter issues."
      ```
- [x] **B2. Fill it.** Type `Issues page` in Area.
      Pass: the text stays; nothing else changes.
      Fail: the field clears or an error shows. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: typed "Issues page" in Area: value stays "Issues page", Title still "CL19 test issue", no toast.
      ```

## C. Dropping a picture attaches it, and asks before replacing (DASH-D1-057)

- [x] **C1. Two pictures to drop.** In a terminal:
      ```
      mkdir -p ~/dashboard-test-19 && F=$(ls -t ~/Pictures/Screenshots/*.png | head -1) && cp "$F" ~/dashboard-test-19/cl19-first.png && cp "$F" ~/dashboard-test-19/cl19-second.png && ls ~/dashboard-test-19
      ```
      Pass: two lines, `cl19-first.png` and `cl19-second.png`.
      Fail: `No such file or directory` (no screenshot yet: press PrtSc once, then run it again), or
      another error. Paste it.

      **Seen:**
      ```
      [agent] PASS: run in the sandbox ($SB/dashboard-test-19 in place of ~/dashboard-test-19, newest picture from $SB/shots): ls printed "cl19-first.png" and "cl19-second.png".
      ```
- [x] **C2. While you drag, the Screenshot box says where it lands.** Open the Files app at
      `~/dashboard-test-19`. Drag `cl19-first.png` over tab 2's page (the new issue is still open).
      Hold it over the page for a moment before you let go, then drop it anywhere on the page.
      Pass:
      - While you hold it over the page, a thin green edge runs round the whole issue form, and
        the `SCREENSHOT` box is highlighted and reads `DROP TO ATTACH TO THE NEW ISSUE`.
      - After the drop, a toast `cl19-first.png attached to the new issue`, and the picture shows in
        the Screenshot box, with its name in the `SCREENSHOT` select.
      <!-- src: web/src/issues/IssueEditor.tsx dropLine(NEW_ISSUE_WHO), attachedLine; web/src/captures/CapturesProvider.tsx window drop (image files) -->
      Fail: no highlight, no toast, or the Screenshot box still reads `NO SCREENSHOT · …`. Say which.
      > Expected, do not report: if the highlight does not show while you drag but the picture is
      > attached after the drop, write `attached, no highlight` in this step's Evidence box. The
      > highlight depends on the file manager telling the browser it is an image.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407, a synthetic dragenter/dragover/drop with a DataTransfer holding cl19-first.png (image/png): during the drag the drop target read "DROP TO ATTACH TO THE NEW ISSUE" and issue-pane had a solid rgb(148, 224, 137) outline; after the drop toast "cl19-first.png attached to the new issue", Screenshot select "cl19-first.png · new", the picture shown. Screenshot evidence/19-2026-10-17_issues-save-drop-compact-manual-tests/C2-drag.png. A real drag from Files is still yours to feel.
      ```
- [x] **C3. Add a pin.** Click `ADD PIN` (it then reads `CLICK TO PLACE`), click once on the
      picture, and type `cl19 pin` in the note field that gets the cursor.
      Pass: a numbered pin `1` on the picture where you clicked, with your note beside it.
      <!-- src: web/src/issues/IssueEditor.tsx pinMode "Click to place" : "Add pin" -->
      Fail: no pin. Say what happens.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: ADD PIN turned into "CLICK TO PLACE"; a click at 30%,40% of the picture put pin "1" at left 29.9% top 39.9%; focus went to "Pin 1 note", which then held "cl19 pin".
      ```
- [x] **C4. Dropping a second picture asks first; Cancel keeps the first.** Drag
      `cl19-second.png` from the Files app onto the page and drop it.
      Pass:
      - A dialog `REPLACE THE SCREENSHOT?` reading `Replace cl19-first.png? Its 1 pin is removed.`,
        with `CANCEL` and `REPLACE`.
      - Press `CANCEL`: the dialog closes, `cl19-first.png` and its pin are still there, and a toast
        reads `cl19-second.png kept in Captures`.
      <!-- src: web/src/issues/IssueEditor.tsx REPLACE_SHOT_TITLE, replaceShotLine, keptLine -->
      Fail: the picture is replaced without asking, or the pin is gone after Cancel. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: dropping cl19-second.png opened "REPLACE THE SCREENSHOT? × Replace cl19-first.png? Its 1 pin is removed. CANCEL REPLACE"; after CANCEL no dialog, select still "cl19-first.png · new", 1 pin, toast "cl19-second.png kept in Captures". Screenshot evidence/19-2026-10-17_issues-save-drop-compact-manual-tests/C4-dialog.png.
      ```
- [x] **C5. Save the issue.** Press `SAVE`. Type the id from the form's label in this step's
      Evidence box.
      Pass: the form's label reads `DASH-D1-NNN · SIMPLEX_DASHBOARD`, the save badge reads `SAVED`,
      and the screenshot with its pin is still shown.
      <!-- src: web/src/issues/IssueEditor.tsx EditorHead issue.id + " · " + issue.project, SaveBadge -->
      Fail: a red toast. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: SAVE -> label "DASH-D1-069 · SIMPLEX_DASHBOARD", badge "SAVED", picture and 1 pin still shown, URL /review/issues?id=DASH-D1-069. Sandbox tickets.db: DASH-D1-069|bug|open|user_report|CL19 test issue (the live DB has no CL19 ticket). Id: DASH-D1-069 (sandbox).
      ```
- [x] **C6. On a saved issue, Replace swaps it.** Drag `cl19-second.png` from the Files app onto
      the page again and drop it, then press `REPLACE` in the dialog.
      Pass:
      - While you drag, the box reads `DROP TO ATTACH TO DASH-D1-NNN` (your C5 id).
      - The dialog reads `Replace cl19-first.png? Its 1 pin is removed.`
      - After `REPLACE`, a toast `cl19-second.png attached to DASH-D1-NNN`, and the new picture
        shows with no pins.
      <!-- src: web/src/issues/IssueEditor.tsx dropLine(issue.id), replaceShotLine, attachedLine -->
      Fail: no dialog, or the old picture stays after Replace. Say which.
      > Expected, do not report: Captures now holds two cards named `cl19-second.png`, one from C4
      > and one from this drop. Each drop stores its own copy; E2 deletes both.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: during the drag the box read "DROP TO ATTACH TO DASH-D1-069"; dialog "Replace cl19-first.png? Its 1 pin is removed."; after REPLACE toast "cl19-second.png attached to DASH-D1-069", select "cl19-second.png", 0 pins, badge SAVED. Screenshot evidence/19-2026-10-17_issues-save-drop-compact-manual-tests/C6.png.
      ```

## D. The issue list stays beside the issue at half width (DASH-D1-058)

- [x] **D1. Make tab 2's window half the screen.** Drag tab 2 out into its own window if it is not
      already, then press Super+Left (the Windows key and the left arrow) so that window takes the
      left half of the screen.
      Pass: the window fills the left half of the screen.
      Fail: it does not snap. Resize it by hand to about half the screen's width instead and say so.

      **Seen:**
      ```
      [agent] For you: the window snap is your desktop. The agent stood in for it with a 960 px viewport for D2 to D5.
      ```
- [x] **D2. The narrow list is beside the open issue.** Look at tab 2 with your C5 issue still open.
      Pass: a narrow column (about 260 px) on the left lists your issues, the C5 issue highlighted
      in it, and the issue's form fills the rest. At its top right, a small button with a panel icon
      whose tooltip reads `Hide the issue list`.
      <!-- src: web/src/issues/IssuesScreen.tsx COMPACT_LIST_PX = 260, compact list (beside < LIST_BESIDE_MIN_WIDTH 1100), "Hide the issue list" -->
      Fail: the form covers the whole width and the list is gone, or the list is above the form.
      Take a screenshot and name it in this step's Evidence box.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 960x1050, sandbox port 4407, DASH-D1-069 open: issue-list-compact 260 px at x 244, 180 rows, the DASH-D1-069 row aria-current=true; issue-pane 444 px beside it; a button labelled "Hide the issue list" (aria-label and title). Screenshot evidence/19-2026-10-17_issues-save-drop-compact-manual-tests/D2.png.
      ```
- [x] **D3. A row in the narrow list opens that issue.** Click another issue in the narrow column
      (any one), then click your C5 issue again.
      Pass: each click opens that issue's form beside the list, and the list stays where it is.
      Fail: the list jumps back to the top, or disappears. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 960x1050, sandbox port 4407: with the narrow list scrolled to 1500 px, clicking visible row VTUB-D1-116 opened "VTUB-D1-116 · LOCALAIVTUBER2" beside the list; scrollTop stayed 1500 and the row stayed at y 439. Clicking DASH-D1-069 then opened it again with the list still beside it.
      ```
- [x] **D4. Hide it, and it stays hidden.** Click `Hide the issue list`, then press F5.
      Pass: the column folds to a thin strip with a button whose tooltip reads
      `Show the issue list`, the form takes the width, and after F5 it is still folded. Click
      `Show the issue list`: the column comes back.
      <!-- src: web/src/issues/IssuesScreen.tsx compactHidden (localStorage, read on mount), COMPACT_RAIL_PX = 40, "Show the issue list" -->
      Fail: the column is back after F5 before you show it, or the button does nothing. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 960x1050, sandbox port 4407: Hide the issue list -> a 40 px rail with "Show the issue list", pane 664 px; localStorage sm_issues_compact_list=hidden; after reload still the 40 px rail; Show the issue list -> 260 px column back with 180 rows.
      ```
- [x] **D5. A new issue keeps the list too.** Click `+ NEW ISSUE` in tab 2's top bar.
      Pass: the empty new-issue form, with the narrow issue list still beside it. Close the empty
      form with its `×` (top right); nothing is saved.
      Fail: the list disappears while writing a new issue. Take a screenshot.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 960x1050, sandbox port 4407: + NEW ISSUE -> label "NEW ISSUE" with the 260 px list still beside it; × closed it to /review/issues with no new editor and no ticket. Screenshot evidence/19-2026-10-17_issues-save-drop-compact-manual-tests/D5.png.
      ```
- [x] **D6. Full width is as before.** Maximise tab 2's window again.
      Pass: the full issue list on the left (as in P4) and the open issue beside it; no narrow column.
      Fail: the narrow column stays at full width. Take a screenshot.

      **Seen:**
      ```
      [agent] PASS: headless Chrome resized 960 -> 1440x900, sandbox port 4407, DASH-D1-069 open: the full issue-list 260 px at x 244 and issue-pane 924 px beside it; no issue-list-compact and no rail.
      ```

## E. Clean up

- [x] **E1. Close the test issue as Won't fix.** In tab 2 open your C5 issue, choose `Won't fix...`
      in its `STATUS` select, type `CL19 test issue, nothing to fix`, and press `WON'T FIX`.
      Pass: the dialog closes and the status badge reads `WON'T FIX`.
      <!-- src: web/src/issues/IssueEditor.tsx WontFixDialog, statusOptions ("Won't fix...") -->
      Fail: a red line under Reason. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: Status "Won't fix..." opened "WON'T FIX DASH-D1-069 ... REASON CANCEL WON'T FIX"; with reason "CL19 test issue, nothing to fix" and WON'T FIX the dialog closed; the row reads "DASH-D1-069 MINOR WON'T FIX CL19 test issue", Status select "Won't fix"; sandbox tickets.db DASH-D1-069|wont_fix.
      ```
- [x] **E2. The test pictures go to the Trash, and the folder is removed.** Click `Captures`. Delete
      the cards named `cl19-first.png` and both `cl19-second.png` with
      each card's trash icon and `Move to trash`. Then in a terminal:
      ```
      rm -r ~/dashboard-test-19 && ls ~/dashboard-test-19 2>/dev/null || echo "scratch folder removed"
      ```
      Pass: each delete shows a toast ending `moved to the trash`, and the terminal prints
      `scratch folder removed`.
      <!-- src: web/src/captures/CapturesScreen.tsx delete toast "<name> moved to the trash" -->
      Fail: a red toast, or the folder is still there. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407 (server run with XDG_DATA_HOME in the sandbox so your real Trash was untouched: 13 entries before and after): three cards deleted with toasts "cl19-second.png moved to the trash", "cl19-second.png moved to the trash", "cl19-first.png moved to the trash"; sandbox Trash/files holds cl19-first.png, cl19-second.png, cl19-second.2.png; rm -r of the scratch folder printed "scratch folder removed". A live run needs its own E1/E2 cleanup.
      ```

---

## Known limits

- Notes, the watched-folder dialog and the memory correction still grey out their Save until
  something is typed. Your rule was about creating a ticket, and those do not create one; they are
  recorded as DASH-D1-062 for you to decide.
- A screen reader hears Project and Title as required (`aria-required`), but not the word
  "required" from the star (DASH-D1-059 F1).
- The drag highlight and the green edge need the file manager to tell the browser the file is an
  image. When it does not, neither shows, but the drop still attaches.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | Shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | Builds the web app if its code changed, starts the dashboard on 127.0.0.1:4317, opens the browser |
| `mkdir -p ~/dashboard-test-19 && cp …` | C1: two copies of your newest screenshot to drop |
| `rm -r ~/dashboard-test-19 …` | E2: removes the scratch folder |

No step spends money or pushes anything. C5's Save creates one real bug ticket, which E1 closes.
