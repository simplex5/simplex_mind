# Captures, Issues and Verify: the whole loop, manual tests (DASH-D1-010)

This walks the dashboard's review loop from your side, start to finish:
- a screenshot lands in Captures (DASH-D1-008);
- you write it up as an issue (DASH-D1-009, DASH-D1-019);
- you log a second issue from a failed checklist step;
- you hand both over as if Claude had fixed them;
- you check the fix on the Verify screen (DASH-D1-010, DASH-D1-028).

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `06-2026-10-17_captures-issues-verify-manual-tests_reviewed.md`. DASH-D1-010 closes only on
your marks.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). B1 expects `SAVE` clickable, the `*` on Project and Title, the line `FIELDS MARKED * ARE REQUIRED` and Area's hint; B2, B4, C2, E15 and E18 point at Evidence boxes instead of the old blanks.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099 after 492188f (the shared HTML-comment rule, DASH-D1-046): this file still parses to the same 62 steps and no step it quotes changed. P1 asks for db7a099.
**Covers:** web/src/issues, web/src/verify, web/src/captures, web/src/checklist, web/src/screens/filters.tsx, web/src/shell/Shell.tsx, web/src/shell/back.tsx, server/routes/issues.py, server/routes/verify.py, server/spend.py, server/captures.py
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.
**Corrected:** re-stamped against e7c3eb9 after checking every step whose cited code changed since
befe668. The Issues chip groups now fold behind a `FILTERS` button and the set chips show as
removable tags (72a74e1, DASH-D1-043): C6 and E17 open `FILTERS` first. P4: the side bar's REVIEW
group ends with `Docs & notes`, the Docs tab has a count, and the callout about the header's case
was wrong (only `<user>_mind` keeps its case) and is gone. A6: the Captures card's select lists
the issues not yet fixed and `+ New issue from this` can be chosen (7d9383b). B6 quotes the
select's issue label, B12 the Attach doc field's new placeholder, and E1's Back-button callout
follows back.tsx. Other checklists' throwaway issues can show in the list (a note before section
C). In Known limits, F9, F21 and F23 are fixed, F6 now has its warning, and F8 is an accepted
limit. Verify's Still broken now goes through a shared helper with unchanged behaviour (E8 to
E14 hold). Earlier: re-stamped against befe668 (the runner now adopts marks saved elsewhere, so E20's reload is no longer needed but still harmless); F4 quotes the dialog's body line in its own case.

**What this changes. Read this before you start.**
- **Two real bug tickets.** Section B creates one and section C creates another. Saving an issue
  creates a real bug ticket in `<user>_dashboard`'s tickets, reported by you. Both are real: they
  show on the Board, and a Claude session's digest may list them while they wait for you. Section
  E closes the first as Done and section F closes the second as Won't fix.
- **Five screenshots.** Section A, C1 and D3 make them. Section F moves all five to your desktop
  Trash with Delete. Use throwaway screenshots taken for this test (press PrtSc on anything).
- **The circle limit.** Section E changes `<user>_dashboard`'s circle limit and puts it back.
- **A scratch folder.** `~/dashboard-test` holds one copied picture until section F removes it.
- **This checklist's marks** are saved as always. Step C2 is failed on purpose. Section E turns it
  back to a pass.

Nothing else is written.

**Two tabs.**
- **Tab 1:** keep this checklist open in the runner and mark every step there.
- **Tab 2:** sections A to F happen in a second tab (P4). Do not mark this checklist in tab 2.
- "The address" means that tab's address bar; the browser may hide the `http://` part.
- The dashboard shows labels, buttons, chips and badges in capitals. The Pass lines quote them as
  you see them.

**Window width.** Keep the window at least 1100 px wide (maximised on a normal screen). Only then do
the Issues list and the Verify queue stand beside the open issue.
<!-- src: web/src/issues/IssuesScreen.tsx LIST_BESIDE_MIN_WIDTH = 1100; web/src/verify/VerifyScreen.tsx QUEUE_BESIDE_MIN_WIDTH = 1100 -->

**Note these as you go.** Several steps ask for a name or an id from an earlier step. Type each
one in the Evidence box of the step named beside it, and look it up there when a later step asks:

- A2 screenshot name: in A2's Evidence box
- The first issue's id: in B2's Evidence box
- The second issue's id: in C2's Evidence box
- Your circle limit before the change: in E15's Evidence box

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h -> develop / f572335 (3e00210 is an ancestor: git merge-base --is-ancestor 3e00210 f572335 succeeds). Sandbox copy is at the same develop f572335.
      ```
- [x] **P2. The dashboard is restarted, so its server and pages are the new build.** In the terminal
      where `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: stop it in its own terminal first), or an error. Paste the output.

      **Seen:**
      ```
      [agent] For you: not run. bin/<user>-dashboard hard-codes port 4317, so the sandbox started python -m server on 4401 instead; its web/dist was already newer than every web/src file, so no build was needed.
      ```
- [x] **P3. Tab 1: this checklist in the runner.** If this checklist is not already open, paste this
      into the address bar and press Enter:
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/06-2026-10-17_captures-issues-verify-manual-tests.md
      ```
      Pass: this checklist, with the toolbar `N OF 62 MARKED`, `SAVED`, `OPEN .MD`,
      `PREVIEW REVIEWED.MD`, `DOWNLOAD`, `SEND BACK`.
      <!-- src: web/src/checklist/view.tsx RunnerToolbar; markCounts total = the steps of this file -->
      Fail: an error line in place of the checklist. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401, /checklists/<user>_dashboard/2026-10-17/06-...md: toolbar read '0 OF 62 MARKED', '0 / 62', 'SAVED', 'OPEN .MD', 'PREVIEW REVIEWED.MD', 'DOWNLOAD', 'SEND BACK'.
      ```
- [x] **P4. Tab 2: the Issues screen with the Verify tab.** Open a new tab, paste this and press Enter:
      ```
      http://127.0.0.1:4317/review/issues?project=<user>_dashboard
      ```
      Pass:
      - The side bar's REVIEW group reads `Issues`, `Checklists`, `Captures`, `Verify`,
        `Docs & notes`.
      - The tabs read `ISSUES`, `CHECKLIST`, `VERIFY`, `CAPTURES`, `DOCS`, each with a count (Docs
        counts <user>_dashboard's docs: `0` on 2026-10-17).
      - The header reads `SIMPLEX_DASHBOARD · DEVELOP @ ` and a commit.
      <!-- src: web/src/shell/Shell.tsx navSections (Review: ... "/review/verify", "/review/docs" "Docs & notes"); web/src/issues/IssuesScreen.tsx Tabs (docs count: docsIndex of the chosen projects), headerLabel; web/src/shell/productName.tsx keepProductName (only "<user>_mind" keeps its case) -->
      Fail: no `Verify` item or tab (the old build: reload the tab after P2). Paste the tab line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401, /review/issues?project=<user>_dashboard: side bar REVIEW reads Issues, Checklists, Captures, Verify, Docs & notes; tabs 'ISSUES 6', 'CHECKLIST 18', 'VERIFY 5', 'CAPTURES 11', 'DOCS 0'; header 'SIMPLEX_DASHBOARD · DEVELOP @ F572335'.
      ```

---

## A. Captures basics (tab 2)

- [x] **A1. The watched-folder badge opens its dialog, and saving it unchanged keeps your folder.**
      Click `Captures` in the side bar, then click the green `WATCHING …` badge in the dashed banner.
      Write the folder it shows in this step's Evidence box. Leave the `Folder` field as it is and press `Save`.
      Pass:
      - The dialog is titled `WATCHED FOLDER`, and its `Folder` field holds your folder.
      - The hint under the field reads `Only screenshots that land here after you save are imported.`
      - After Save, the dialog closes, a toast `Watching <your folder>` shows (your home folder
        written `~`), and the badge reads the same folder as before.
      <!-- src: web/src/captures/CapturesScreen.tsx WatchFolderDialog (title "Watched folder", hint), saved() toast("Watching " + s.watch_folder_display), WatchBadge -->
      Fail: no dialog, a different folder, or an error under the field. Paste the line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: badge 'WATCHING <sandbox>/shots'; click opened dialog 'WATCHED FOLDER' with 'FOLDER*' holding the same folder and hint 'Only screenshots that land here after you save are imported.'; after SAVE the dialog closed (0 dialogs), toast 'Watching <sandbox>/shots', badge unchanged. The sandbox folder is under /tmp, so no '~' shortening shows.
      ```
- [x] **A2. A PrtSc lands in the grid with a toast within about 10 seconds.** Press PrtSc and save a
      screenshot of anything. On GNOME the screenshot tool opens: press Enter or click its round
      button. Then look at the Captures page in tab 2. Type the new card's name in
      this step's Evidence box.
      Pass: within about 10 seconds a toast `Screenshot from … captured`, and a new card at the top
      of the grid with that name, a `NEW` badge, and `Unassigned` in its select.
      <!-- src: web/src/captures/CapturesProvider.tsx announce toast(c.name + " captured"); server/captures.py POLL_SECONDS = 2.0, CAPTURES_POLL_MS = 5000; CapturesScreen.tsx CaptureCard (Badge New, UNASSIGNED) -->
      Fail: no toast or no card after 20 seconds. Paste the badge's text (the watched folder may
      not be the one your screenshot tool saves to).

      **Seen:**
      ```
      [agent] For you: the PrtSc key is yours. Stand-in checked: a new PNG written into the watched folder as 'Screenshot from 2026-10-18 17-38-37.png' gave toast 'Screenshot from 2026-10-18 17-38-37.png captured' after 7.5 s, and it became the first card with NEW and 'Unassigned' chosen.
      ```
- [x] **A3. A paste on another Review screen is captured too.** GNOME also copied the A2 screenshot
      to the clipboard. Click `Issues` in the side bar, click an empty part of the page (not a text
      field), and press Ctrl+V.
      Pass: a toast `Pasted HH:MM:SS.png captured`, with the time of the paste.
      <!-- src: web/src/captures/CapturesProvider.tsx onPaste -> upload(files, "pasted"); uploadName "Pasted " + now.toTimeString().slice(0, 8) -->
      Fail: no toast, or the page shows the image in place of the dashboard. Say which.
      > Expected, do not report: if the clipboard holds no image (some screenshot tools do not
      > copy), nothing happens. Copy any image first (right-click an image, Copy image) and paste
      > again.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401, Issues screen: an image put on the browser clipboard (navigator.clipboard.write), a click on an empty spot, then real Ctrl+V gave toast 'Pasted 17:38:46.png captured'. The OS screenshot tool's clipboard was not involved.
      ```
- [x] **A4. Make a picture to drop.** This copies your newest screenshot into a scratch folder:
      ```
      mkdir -p ~/dashboard-test && cp "$(ls -t ~/Pictures/Screenshots/*.png | head -1)" ~/dashboard-test/cl06-drop.png && ls ~/dashboard-test
      ```
      Pass: `cl06-drop.png`.
      Fail: `cp: cannot stat` (your screenshots are not in `~/Pictures/Screenshots`: copy any PNG to
      `~/dashboard-test/cl06-drop.png` by hand and tick this). Paste the output.

      **Seen:**
      ```
      [agent] PASS: run with sandbox paths (~/Pictures/Screenshots -> $SB/shots, ~/dashboard-test -> $SB/dashboard-test): mkdir -p ... && cp "$(ls -t $SB/shots/*.png | head -1)" .../cl06-drop.png && ls -> 'cl06-drop.png'. A live run writes ~/dashboard-test (F5 removes it).
      ```
- [x] **A5. A drop from Files on another Review screen is captured.** Click `Verify` in the side bar.
      Open the Files app at `~/dashboard-test`, drag `cl06-drop.png` onto the Verify page and release.
      Pass: a toast `cl06-drop.png captured`.
      <!-- src: web/src/captures/CapturesProvider.tsx onDrop -> upload(files, "dropped") -->
      Fail: nothing happens, or the browser opens the image in the tab. Say which.

      **Seen:**
      ```
      [agent] For you: the drag from the Files app is yours. Stand-in checked: a dragenter/dragover/drop event carrying cl06-drop.png dispatched on the Verify page gave toast 'cl06-drop.png captured', and the tab stayed on /review/verify.
      ```
- [x] **A6. The assign select offers Unassigned, the open issues, and New issue from this.** Click
      `Captures`. On the `cl06-drop.png` card, open its select (do not change it).
      Pass:
      - `Unassigned` first (chosen). Then, under one heading per project, every issue not yet fixed
        (open, in progress or blocked) as `<id> · <title>`; none at all if you have no such issue.
        Last, `+ New issue from this`, which can be chosen (do not choose it here: it opens a new
        issue's form).
      - The A2, A3 and A5 cards all sit at the top with `NEW` badges.
      - Close the select with Escape.
      <!-- src: web/src/captures/model.ts assignChoices (UNASSIGNED, UNFIXED issues of every project grouped by project, sorted newest first, issueLabel; NEW_ISSUE enabled unless the capture belongs to an issue); web/src/captures/CapturesScreen.tsx CaptureCard (Badge New while no owner) -->
      Fail: `+ New issue from this` is greyed out (the page before 7d9383b), or a closed issue is
      offered. Paste the options.
      > Expected, do not report: right after a load the select can read `Loading issues…` and be
      > greyed out for a moment. It waits for the issues list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: cl06-drop.png select is enabled; options: 'Unassigned' (selected) first, then optgroups <user>_mind, app_test2, comfyui, cornucopia2, localaivtuber2, make_big with '<id> · <title…>' rows (no <user>_dashboard group: none of its issues is open), last '+ New issue from this' (not disabled). Top three cards: cl06-drop.png, Pasted 17:38:46.png, Screenshot from 2026-10-18 17-38-37.png, each with NEW. Opening the native select and Escape were not exercised. Evidence: evidence/06-2026-10-17_captures-issues-verify-manual-tests/A6.png
      ```

## B. The first issue (tab 2)

- [x] **B1. A new issue's form, in <user>_dashboard.** Click `Issues`, then `NEW ISSUE` in the top
      bar. In the form's project select (top right of the form) choose `<user>_dashboard`.
      Pass:
      - The form is labelled `NEW ISSUE`.
      - `PROJECT *` and `TITLE *` carry a star: both are required (DASH-D1-059).
      - Under the fields, a `SAVE` button that is not greyed, and the line
        `FIELDS MARKED * ARE REQUIRED` (the title is still empty).
      - Area has a grey line under it: `Optional · the part of the app the problem is in, e.g.
        Captures, Board, Checklist runner. Used to group and filter issues.`
      - The screenshot box reads `NO SCREENSHOT · PASTE (CTRL+V), DROP A FILE, OR PICK ONE FROM THE INBOX`.
      <!-- src: web/src/issues/IssueEditor.tsx NewIssueEditor EditorHead "New issue", REQUIRED_LINE (shown until project and title are both set), AREA_HINT, Select/Input required (RequiredMark); NO_SCREENSHOT -->
      Fail: no form, or the line names another project. Paste the line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: NEW ISSUE, project <user>_dashboard chosen: form labelled 'NEW ISSUE'; 'PROJECT*' and 'TITLE*' (each with '(REQUIRED)' for screen readers); SAVE enabled (isDisabled false); save line 'FIELDS MARKED * ARE REQUIRED'; under AREA 'Optional · the part of the app the problem is in, e.g. Captures, Board, Checklist runner. Used to group and filter issues.'; box 'NO SCREENSHOT · PASTE (CTRL+V), DROP A FILE, OR PICK ONE FROM THE INBOX'. Evidence: evidence/06-2026-10-17_captures-issues-verify-manual-tests/B1.png
      ```
- [x] **B2. Save creates the ticket.** Type the title `CL06 test issue: the clock wraps under the title`,
      choose Severity `minor`, type Area `CL06 test`, then press `SAVE`. Type the id from the form's
      label in this step's Evidence box.
      Pass:
      - The form's label now reads `DASH-D1-NNN · SIMPLEX_DASHBOARD`, and the save badge reads `SAVED`.
      - The address ends in `id=DASH-D1-NNN`.
      - The list on the left has a row with that id, a `MINOR` badge, an `OPEN` badge, the title,
        and a line `0k tokens · 0 sessions`.
      <!-- src: web/src/issues/IssueEditor.tsx EditorHead issue.id + " · " + issue.project, SAVE_BADGE; IssuesScreen.tsx onCreated setQuery({id}), IssueRow spend line kTokens + "k tokens · " + plural(sessions) -->
      Fail: a red toast (paste it), or no row. Paste the label.
      > Expected, do not report: `0k tokens · 0 sessions`. A brand-new ticket has no Claude session
      > that mentions it, so its spend reads 0 (rulings R-D30 and R-D32).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: after SAVE the label read 'DASH-D1-069 · SIMPLEX_DASHBOARD', badge 'SAVED', address '...?project=<user>_dashboard&id=DASH-D1-069'; first list row 'DASH-D1-069 MINOR OPEN CL06 test issue: the clock wraps under the title 0k tokens · 0 sessions'. (Sandbox id; yours will differ.)
      ```
- [x] **B3. The ticket is real.** Run:
      ```
      cd ~/projects/<user>_mind && venv/bin/<user> ticket list --target <user>_dashboard --query "CL06 test issue" | head -3
      ```
      Pass: a header, a dashes line, and a row with your B2 id: `bug`, `open`, `medium`, `user_report`,
      and the title.
      <!-- src: server/routes/issues.py create_issue (ticket_type bug, origin user_report, priority from severity: minor -> medium) -->
      Fail: no row, or another type, origin or priority. Paste the output.

      **Seen:**
      ```
      [agent] PASS: sandbox brain: <user> ticket list --target <user>_dashboard --query "CL06 test issue" | head -3 -> header, dashes, 'DASH-D1-069  bug  open  medium  user_report ... <user>_dashboard  CL06 test issue: the clock wraps under the title'.
      ```
- [x] **B4. Attach the A2 screenshot.** In the editor's `SCREENSHOT` select, choose the A2 screenshot
      (its name is in A2's Evidence box, ending ` · new`).
      Pass: the screenshot shows in a box with a 2 px border, an `ADD PIN` button is beside the
      select, and the badge goes `SAVING` then `SAVED`.
      <!-- src: web/src/issues/IssueEditor.tsx Screenshot (options c.name + " · new"), Shot, "Add pin" -->
      Fail: an error toast, or the box stays empty. Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: SCREENSHOT option 'Screenshot from 2026-10-18 17-38-37.png · new' chosen: the shot box has border '2px solid' and holds the 1440x900 image, 'ADD PIN' shows beside the select, badge went saving > saved, no toast.
      ```
- [x] **B5. Two pins with notes.**
      1. Click `ADD PIN` (it reads `CLICK TO PLACE`).
      2. Click somewhere on the screenshot.
      3. Type `first pin` in the note field that gets the cursor.
      4. Click `ADD PIN` again, click another place, and type `second pin`.
      5. Click an empty part of the page.

      Pass: two numbered circles `1` and `2` on the screenshot where you clicked. Under the picture
      are two rows, `1` with `first pin` and `2` with `second pin`, each with an `×`. The badge ends
      at `SAVED`.
      <!-- src: web/src/issues/IssueEditor.tsx Screenshot place() (focus the new pin's note), pin-row, Pin N note placeholder "What is wrong here?" -->
      Fail: a pin lands somewhere else than the click, or a note is lost after the click away. Say
      which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: ADD PIN read 'CLICK TO PLACE' both times; clicks at 30%,30% and 70%,65% of the image gave pins '1' and '2' (packet: '[1] at 29.9%, 29.8%', '[2] at 70%, 65.1%'), the cursor went to 'Pin 1 note' then 'Pin 2 note'; rows '1 first pin' and '2 second pin', each with a 'Remove pin N' x; badge ended SAVED. Note: focusing a pin's note scrolls the page (the pin moved ~335 px up the viewport), which you may notice. Evidence: evidence/06-2026-10-17_captures-issues-verify-manual-tests/B5.png
      ```
- [x] **B6. The Captures card now names the issue.** Click `Captures`, find the A2 card, then come
      back with the browser's Back button.
      Pass: the A2 card's select reads your B2 id and the start of its title, cut with `…`, and its
      `NEW` badge is gone. Back returns to the issue with its pins.
      <!-- src: server/routes/issues.py relink (capture issue field); web/src/captures/CapturesScreen.tsx CaptureCard (Badge New only while no owner, the select's value the owner); web/src/captures/model.ts issueLabel (cut to ISSUE_LABEL_MAX 56 characters) -->
      Fail: the card still reads `Unassigned`. Paste what it reads.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: on Captures the A2 card's select read 'DASH-D1-069 · CL06 test issue: the clock wraps under th…' and that card has no NEW badge (cl06-drop.png still has one); browser Back returned to '...&id=DASH-D1-069' with 2 pins, notes 'first pin', 'second pin'.
      ```
- [x] **B7. Expected and Actual.** Type `The clock stays on one line.` in `EXPECTED` and
      `The clock wraps under the title.` in `ACTUAL`, then click an empty part of the page.
      Pass: the badge goes `SAVING` then `SAVED`, and both texts stay.
      Fail: `NOT SAVED`, or a text disappears. Paste any toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: after typing both and a click away the badge went saving > saved; EXPECTED 'The clock stays on one line.', ACTUAL 'The clock wraps under the title.'; no toast.
      ```
- [x] **B8. Repro steps typed and added.** In `REPRO STEPS`:
      1. Type `Open the Issues screen` in the `ADD A STEP AND PRESS ENTER` field and press Enter.
      2. Type `Look at the clock` and press `ADD`.
      3. Type `Open the issue` and press Enter.

      Pass: three numbered rows, `1. Open the Issues screen`, `2. Look at the clock`,
      `3. Open the issue`, each with up, down and `×`.
      <!-- src: web/src/issues/ReproSteps.tsx add() (Enter or Add), the numbered list -->
      Fail: a step is missing or out of order. Paste the list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: field placeholder 'Add a step and press Enter'; Enter, ADD, Enter gave '1. Open the Issues screen', '2. Look at the clock', '3. Open the issue', each with Move up, Move down, Remove buttons.
      ```
- [x] **B9. Reorder.** Click the up arrow on step 3.
      Pass: the list reads `1. Open the Issues screen`, `2. Open the issue`, `3. Look at the clock`.
      Fail: another order. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: 'Move step 3 up' -> '1. Open the Issues screen', '2. Open the issue', '3. Look at the clock'.
      ```
- [x] **B10. Edit a step in place.** Click the text of step 3, change it to `Look at the clock beside the title`
      and press Enter.
      Pass: step 3 reads `Look at the clock beside the title`, and the badge ends at `SAVED`.
      <!-- src: web/src/issues/ReproSteps.tsx StepEdit (Enter keeps, Escape restores), endEdit -->
      Fail: the old text comes back, or the step goes. Paste the list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: click on step 3 text, new text, Enter -> '3. Look at the clock beside the title'; badge saving > saved.
      ```
- [ ] **B11. Dictate.** Click `DICTATE` and say: "open the board then click the next button". Click
      `STOP DICTATION` when you are done.
      Pass: one of these three.
      - Two new steps, `4. Open the board` and `5. Click the next button` ("next" inside a sentence
        does not split it, ruling R-D26).
      - Or a yellow toast `Dictation is not available in this browser` (Firefox has no speech input).
      - Or a toast starting `Dictation stopped:`, such as `Dictation stopped: network` (Brave and
        Chromium have the speech interface but no speech service).
      <!-- src: web/src/issues/ReproSteps.tsx toggleRec (DICTATION_UNAVAILABLE, "Dictation stopped: " + e.error); web/src/issues/model.ts splitDictation -->
      Fail: steps split as `Click the`, `Button`, or the button does nothing and shows no toast.
      Write which browser you use.

      **Seen:**
      ```
      i don't see what you're talking about. there is no next button
      ```
- [x] **B12. A Context doc.** Click `+ ATTACH DOC`, type `no-such-file.md` and press Enter. Then
      clear the field, type `CLAUDE.md.ref` and press Enter.
      Pass:
      - The field reads `Or type a path relative to the project folder, e.g. docs/spec.md` before
        you type.
      - The first try shows a red line under the field:
        `doc no-such-file.md is not a file inside the project's folder /home/<user>/projects/<user>_dashboard`.
      - The second adds a purple tag `CLAUDE.md.ref` after `CONTEXT`, and the field closes.
      <!-- src: server/routes/issues.py _check_doc; web/src/issues/IssueEditor.tsx ContextDocs (the doc select only when the project's docs index has docs; the typed path's Input placeholder, error under the field, Tag) -->
      Fail: the refusal shows as a toast as well, or the tag does not appear. Say which.
      > Expected, do not report: no doc select above the field. It lists the project's indexed
      > docs, and <user>_dashboard has none (on 2026-10-17).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: field placeholder 'Or type a path relative to the project folder, e.g. docs/spec.md' (no doc select); 'no-such-file.md' + Enter -> line under the field 'doc no-such-file.md is not a file inside the project's folder <sandbox>/dash' (the sandbox path stands where yours reads /home/<user>/projects/<user>_dashboard), no toast; 'CLAUDE.md.ref' + Enter -> tag 'CLAUDE.md.ref' after CONTEXT (background rgb(108,94,181), purple), field closed, no toast.
      ```
- [x] **B13. NOT SAVED shows only on a failed save, and Retry recovers.** Select the whole title (the
      big green line), delete it, and click an empty part of the page. Then type the title again,
      `CL06 test issue: the clock wraps under the title`, and click an empty part of the page.
      Pass:
      - After the delete: a red toast `title must not be blank`, and the badge reads `NOT SAVED`
        with a `RETRY` button beside it.
      - After you type it back: the badge reads `SAVED` and `RETRY` is gone.
      <!-- src: web/src/issues/IssueEditor.tsx on.blur (blank title kept unsaved, toast TITLE_BLANK), SaveBadge (failed -> "Not saved" + Retry), SAVE_BADGE -->
      Fail: the badge reads `SAVED` while the title is blank, or stays `NOT SAVED` after you type it
      back. Paste the badge.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: title cleared + click away -> toast 'title must not be blank', badge 'NOT SAVED' with 1 RETRY button; retyped + click away -> badge failed > saving > saved, 'SAVED', RETRY gone.
      ```
- [x] **B14. The packet: the template, the pinned copy and Send.** Scroll to `PACKET FOR CLAUDE CODE`
      (below the editor, or beside it on a very wide window).
      Pass:
      - Badge `DRAFT`, and `TEMPLATE` reads `Fix this issue`.
      - The dark text starts `Fix the issue below.` and then has
        `## DASH-D1-NNN · CL06 test issue: the clock wraps under the title`, then
        `<user>_dashboard @ develop (` and a commit, then `Severity: minor · Area: CL06 test`.
      - It holds `Expected`, `Actual` and `Repro steps` with their lines.
      - It holds a `Screenshot: /home/<user>/projects/<user>_dashboard/data/captures/…` line, the
        two pins as `[1] at …%, …% - first pin` and `[2] at …%, …% - second pin`, and
        `Pinned copy: /home/<user>/projects/<user>_dashboard/data/issues/DASH-D1-NNN-pins.png`.
      - It holds `Context` with `CLAUDE.md.ref`.
      - `SEND TO CLAUDE CODE` is greyed out. Resting the mouse on it shows
        `Sending arrives with the Claude runner (DASH-D1-037)`.
      <!-- src: web/src/issues/packet.ts issuePacket (head, sections, Pinned copy line), SEND_LATER; web/src/issues/PacketCard.tsx; server/issues.py DEFAULT_TEMPLATES fix intro -->
      Fail: a part is missing. Paste the dark text.
      > Expected, do not report: right after a pin change the `Pinned copy` line can be missing
      > for a moment, while the page draws the copy and uploads it (ruling R-D24).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: card 'PACKET FOR CLAUDE CODE' badge 'DRAFT', TEMPLATE 'Fix this issue'; text 'Fix the issue below. ...', '## DASH-D1-069 · CL06 test issue: the clock wraps under the title', '<user>_dashboard @ develop (f572335)', 'Severity: minor · Area: CL06 test', Expected/Actual/Repro steps with their lines, 'Screenshot: <sandbox>/dash/data/captures/c88ff8ac46ec8.png', '[1] at 29.9%, 29.8% - first pin', '[2] at 70%, 65.1% - second pin', 'Pinned copy: <sandbox>/dash/data/issues/DASH-D1-069-pins.png', 'Context  CLAUDE.md.ref'; SEND TO CLAUDE CODE disabled, title 'Sending arrives with the Claude runner (DASH-D1-037)' (Send off: the runner is on hold).
      ```
- [x] **B15. Another template, and Copy.** Choose `Investigate only` in `TEMPLATE`, press `COPY`, then
      in tab 1 paste (Ctrl+V) into this step's `EVIDENCE` box.
      Pass:
      - The dark text now starts `Investigate the issue below. Do not change any files.`
      - A toast `Packet copied`.
      - The pasted text starts with the same line and ends `Stop after the report.`
      <!-- src: web/src/issues/PacketCard.tsx PACKET_COPIED; server/issues.py DEFAULT_TEMPLATES investigate intro/outro -->
      Fail: the text does not change, or the paste differs from the dark text. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: 'Investigate only' -> text starts 'Investigate the issue below. Do not change any files. ...'; COPY -> toast 'Packet copied'; navigator.clipboard.readText() equals the dark text, starts with the same line and ends 'Stop after the report.' (Pasting into the runner's Evidence box not done.)
      ```

## C. The second issue, from a failed step of this checklist (tab 1 and tab 2)

**Other checklists' throwaway issues.** The Issues list holds closed issues too. If you ran
checklist 13 or 15 before this one, its closed throwaway issue (`CL13 test issue: …`,
`Checklist probe drag: user-reported bug`) is in the <user>_dashboard list as well. The counts
in C4, C6 and E17 then include it, and in E16 and E17 the Checklist probe bug can read
`· circling` too (it has 2 attempts). Count only the B2 and C2 issues.

- [x] **C1. A screenshot for the second issue.** Press PrtSc and save another screenshot.
      Pass: in tab 2, a toast `Screenshot from … captured`.
      Fail: no toast after 20 seconds.

      **Seen:**
      ```
      [agent] For you: the PrtSc key is yours. Stand-in checked: a new PNG 'Screenshot from 2026-10-18 17-44-16.png' in the watched folder gave toast 'Screenshot from 2026-10-18 17-44-16.png captured' in the second tab.
      ```
- [x] **C2. Fail this step on purpose.**
      Pass: Log issue with screenshot opens the new issue, titled after this step.

      In tab 1, on this step:
      1. Click `FAIL`.
      2. Type `CL06: logged on purpose from the checklist` in `WHAT YOU SAW`.
      3. Leave the screenshot select as it is (it picks the newest unassigned screenshot, the C1 one).
      4. Click `LOG ISSUE WITH SCREENSHOT`.

      Type the new id in this step's Evidence box. Leave this step marked FAIL: section E turns it
      into a pass.

      What to check: tab 1 now shows the Issues screen with the new issue open. The address ends in
      `?project=<user>_dashboard&id=DASH-D1-NNN`. The issue has:
      - the title `C2 failed: Fail this step on purpose.`;
      - severity `major`;
      - Expected `Log issue with screenshot opens the new issue, titled after this step.`;
      - Actual `CL06: logged on purpose from the checklist`;
      - the C1 screenshot;
      - the Context tag `testing/2026-10-17/06-2026-10-17_captures-issues-verify-manual-tests.md`.
      <!-- src: web/src/checklist/ChecklistRunner.tsx issueFromStep (title id + " failed: " + plain(title), severity major, expected = Pass lines, actual = seen, docs [path_rel]), logIssue navigate(issueHref); StepCard.tsx StepIssue (newest unassigned capture by default) -->
      Fail: a red toast (paste it), or the runner stays. Paste the issue's title.
      > This second ticket is real too. Section F closes it as Won't fix.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401, runner tab: FAIL, 'CL06: logged on purpose from the checklist' typed, screenshot select defaulted to the C1 shot 'Screenshot from 2026-10-18 17-44-16.png', LOG ISSUE WITH SCREENSHOT -> tab went to '/review/issues?project=<user>_dashboard&id=DASH-D1-070'; title 'C2 failed: Fail this step on purpose.', severity 'major', Expected 'Log issue with screenshot opens the new issue, titled after this step.', Actual 'CL06: logged on purpose from the checklist', screenshot the C1 one, Context tag 'testing/2026-10-17/06-2026-10-17_captures-issues-verify-manual-tests.md'. Marks were saved in the sandbox only; your runner's C2 is untouched.
      ```
- [x] **C3. Back to this checklist, with the issue chip on C2.** In tab 1, press the browser's Back
      button (or Alt+Left).
      Pass: this checklist again. C2 shows `FAIL` lit, your text under `WHAT YOU SAW`, and in place
      of the Log issue button a chip with the C2 id. A click on the chip opens that issue; come back
      with Back.
      <!-- src: web/src/checklist/StepCard.tsx StepIssue chip (step-issue, issueHref); ChecklistRunner.tsx logIssue saves the mark with issue before navigating -->
      Fail: no chip, or C2 is no longer failed. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: Back returned to the runner; C2 FAIL aria-pressed=true, text kept, chip 'DASH-D1-070' in place of the Log issue button (0 such buttons); the chip opened '/review/issues?project=<user>_dashboard&id=DASH-D1-070', Back returned to the runner.
      ```
- [x] **C4. The list's sorts with two issues.** In tab 2, paste the P4 address again and press Enter,
      so the list holds <user>_dashboard's issues only:
      ```
      http://127.0.0.1:4317/review/issues?project=<user>_dashboard
      ```
      Open the `SORT` select and look at its options, then choose `Severity`.
      Pass:
      - The options are `Date reported`, `Last updated`, `Severity`, `Spend`, `Attempts`.
      - The list holds the C2 issue and the B2 issue, and nothing else.
      - With the default `Date reported`, `NEWEST FIRST`, the C2 issue is above the B2 issue.
      - With `Severity`, the C2 issue (`MAJOR`) is above the B2 issue (`MINOR`), and the address
        holds `sort=severity`.
      <!-- src: web/src/issues/model.ts ISSUE_SORTS -->
      Fail: other options, or another order. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: SORT options 'Date reported', 'Last updated', 'Severity', 'Spend', 'Attempts'; default NEWEST FIRST order starts DASH-D1-070 (C2), DASH-D1-069 (B2); Severity puts 070 (MAJOR) above 069 (MINOR), address '...&sort=severity'. Data note: the list also held 6 existing <user>_dashboard issues (DASH-D1-061, 059, 060, 057, 056 awaiting you, 053 done), so 'nothing else' does not hold on today's data; your live list has the same 6.
      ```
- [x] **C5. Spend and Attempts sort too.** Choose `Spend`, then `Attempts`, then click the direction
      button once.
      Pass: the address holds `sort=spend`, then `sort=attempts`, then also `dir=asc`. Both rows stay
      in the list.
      <!-- src: web/src/issues/model.ts ISSUE_SORTS spend (compareBy(spent, reported)), attempts (compareBy(tried, reported)) -->
      Fail: a row disappears, or the address does not change. Paste the address.
      > Expected, do not report: both issues have 0 tokens and 0 attempts now, so these two sorts
      > fall back to Date reported. Section E shows Attempts and Circling telling them apart.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: address '...&sort=spend', then '...&sort=attempts', then '...&sort=attempts&dir=asc'; both 069 and 070 stayed in the list.
      ```
- [ ] **C6. The chips.** The chip groups are folded behind the `FILTERS` button in the toolbar.
      1. Click `FILTERS`, click `+ CL06 TEST` in the `AREA` group, then click `FILTERS` again to fold
         the groups.
      2. Remove the `AREA: CL06 test` tag beside the button with its `×`.
      3. Click `FILTERS`, click `+ MAJOR` in `SEVERITY`, and remove it with its `×` in the open
         group. Click `FILTERS` to fold the groups again.

      Pass:
      - With `CL06 test` only the B2 issue is listed, the address holds `area=CL06+test` (or
        `area=CL06%20test`), and the count line reads `1 OF 2 ISSUES`.
      - With the groups folded, the button reads `FILTERS · 1` and the tag beside it reads
        `AREA: CL06 test`. Its `×` brings both issues back, and the button reads `FILTERS`.
      - With `major` only the C2 issue is listed.
      - The open groups include `CIRCLING`, offering `+ CIRCLING` and `+ NOT CIRCLING`.
      - After both removals, `2 OF 2 ISSUES`.
      <!-- src: web/src/issues/IssuesScreen.tsx (the Filters button "Filters" + " · " + set, FilterRow only while filtering, ChosenTags while folded and set), count line list.length + " of " + all.length + " issues"; web/src/screens/filters.tsx ChosenTags (group name uppercase, the value as it is, onRemove); web/src/issues/model.ts issueFilters (area, severity, circling) -->
      Fail: the wrong row stays, the count is wrong, or no tag shows beside `FILTERS` while a chip
      is set. Paste the count line and the toolbar.
      > Expected, do not report: no chip groups show until you click `FILTERS`. They fold behind it
      > so the toolbar stays one row (DASH-D1-043).

      **Seen:**
      ```
      [agent] FAIL (CHECKLIST STALE): the chips work, three quoted values do not match f572335 (nor 3e00210). Worked: + CL06 TEST lists only DASH-D1-069, address 'area=CL06+test', tag 'AREA: CL06 test' with x brings the rows back; + MAJOR lists 070 (plus DASH-D1-059 and 053, existing major issues); CIRCLING group offers '+ CIRCLING', '+ NOT CIRCLING'. Differs: count line read '1 OF 181 ISSUES · BUGS YOU REPORTED' and '8 OF 181 ...' (the total counts every project's bugs, not 2); folded button read 'FILTERS · 2' with tags 'AREA: CL06 test x PROJECT: <user>_dashboard x' (the P4 address's project counts as a chip), and after the x it read 'FILTERS · 1', not 'FILTERS'. Possibly worth a look: the 'of 181' total ignores the chosen project.
      ```
- [x] **C7. The batch dialog: both open issues, most severe first.** Click `SEND OPEN TO CLAUDE` in
      the top bar.
      Pass:
      - A dialog titled `SEND OPEN ISSUES TO CLAUDE CODE`.
      - Two rows, `1.` the C2 issue and `2.` the B2 issue, each with a ticked box and up and down
        arrows.
      - The line `ORDER · SORTED BY SEVERITY, THEN YOURS`.
      - Footer: `CANCEL`, `COPY 2 IN THIS ORDER`, and a greyed `SEND 2 IN THIS ORDER`.
      <!-- src: web/src/issues/BatchDialog.tsx BATCH_TITLE, batchOrder (open issues of the list, severity), footer -->
      Fail: other rows, or another order. Paste the rows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: dialog 'SEND OPEN ISSUES TO CLAUDE CODE'; rows '1. DASH-D1-070' and '2. DASH-D1-069', both ticked, each with 2 arrows; line 'ORDER · SORTED BY SEVERITY, THEN YOURS'; footer 'CANCEL / COPY 2 IN THIS ORDER / SEND 2 IN THIS ORDER(disabled)'. Evidence: evidence/06-2026-10-17_captures-issues-verify-manual-tests/C7.png
      ```
- [x] **C8. Reorder, sort and include.**
      1. Click the up arrow on the B2 row.
      2. Choose `Date reported` in the dialog's `SORT`.
      3. Untick the B2 row's box.

      Pass:
      - After 1: the B2 issue is `1.` and C2 is `2.`.
      - After 2: C2 is first again (newest reported first), and the line reads
        `ORDER · SORTED BY DATE REPORTED, THEN YOURS`.
      - After 3: the B2 row is faded and numbered `-`, and the button reads `COPY 1 IN THIS ORDER`.
      <!-- src: web/src/issues/BatchDialog.tsx move, resort (sortBatch reported newest first), include, batch-number "-" -->
      Fail: a number or the button text is wrong. Paste the rows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: after 1 '1. DASH-D1-069', '2. DASH-D1-070'; after 2 (Date reported) '1. DASH-D1-070', '2. DASH-D1-069', line 'ORDER · SORTED BY DATE REPORTED, THEN YOURS'; after 3 the 069 row reads '-' at opacity 0.5 and the button 'COPY 1 IN THIS ORDER'.
      ```
- [x] **C9. Copy N in this order, then Cancel.** Tick the B2 box again and press
      `COPY 2 IN THIS ORDER`. Paste (Ctrl+V) into this step's `EVIDENCE` box in tab 1.
      Then press `CANCEL` in tab 2.
      Pass:
      - A toast `Packet of 2 issues copied`.
      - The pasted text has the line
        `Fix these in order. Finish and test each one before starting the next.`, then the C2
        packet, a line `---`, and the B2 packet.
      - Cancel closes the dialog and nothing else changes.
      <!-- src: web/src/issues/BatchDialog.tsx copy toast; packet.ts BATCH_LINE, BATCH_SEPARATOR -->
      Fail: another toast, or the packets are in another order. Paste the first lines.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: re-ticked, COPY 2 IN THIS ORDER -> toast 'Packet of 2 issues copied'; clipboard: the template intro, then 'Fix these in order. Finish and test each one before starting the next.', then '## DASH-D1-070 · C2 failed: ...', a '---' line (line 19 of 45), then '## DASH-D1-069 · CL06 test issue: ...'; CANCEL closed the dialog (0 dialogs), address unchanged. (Pasting into the runner's Evidence box not done.)
      ```

## D. Handing over: park both issues as if Claude had fixed them (terminal, then tab 2)

- [x] **D1. Park the first issue.** This finds the B2 issue by its title, then sets it to
      pending_user_verification with a note, the way a Claude session hands a fix to you:
      ```
      cd ~/projects/<user>_mind && ID=$(venv/bin/<user> ticket list --target <user>_dashboard --type bug --query "CL06 test issue" | awk '$1 ~ /^DASH-/ {print $1; exit}') && [ -n "$ID" ] && echo "ID=$ID" && venv/bin/<user> ticket update --id "$ID" --status pending_user_verification --note "CL06 D1: parked by hand as if Claude had fixed it" | head -1
      ```
      Pass: `ID=DASH-D1-NNN` with your B2 id, then `OK DASH-D1-NNN updated`.
      <!-- src: <user>_mind src/utils/agent_skills/tickets/ticket_update.py cli_finish ok=f"{ticket_id} updated"; _common.py cli_finish "OK ..." -->
      Fail: no `ID=` line (the search found nothing), another id, or a line starting `ERROR`. Paste
      the output.

      **Seen:**
      ```
      [agent] PASS: sandbox brain (cd $BR, sandbox <user>): 'ID=DASH-D1-069' then 'OK DASH-D1-069 updated'.
      ```
- [x] **D2. Park the second issue.**
      ```
      cd ~/projects/<user>_mind && ID=$(venv/bin/<user> ticket list --target <user>_dashboard --type bug --query "failed: Fail this step on purpose" | awk '$1 ~ /^DASH-/ {print $1; exit}') && [ -n "$ID" ] && echo "ID=$ID" && venv/bin/<user> ticket update --id "$ID" --status pending_user_verification --note "CL06 D2: parked by hand as if Claude had fixed it" | head -1
      ```
      Pass: `ID=DASH-D1-NNN` with your C2 id, then `OK DASH-D1-NNN updated`.
      Fail: as D1. Paste the output.

      **Seen:**
      ```
      [agent] PASS: sandbox brain, run 61 s after D1: 'ID=DASH-D1-070' then 'OK DASH-D1-070 updated'.
      ```
- [x] **D3. The after screenshot.** Press PrtSc and save one more screenshot. This one stands for
      "the screen after Claude's fix".
      Pass: in tab 2, a toast `Screenshot from … captured`.
      Fail: no toast after 20 seconds.

      **Seen:**
      ```
      [agent] For you: the PrtSc key is yours. Stand-in checked: 'Screenshot from 2026-10-18 17-48-46.png' written into the watched folder gave toast 'Screenshot from 2026-10-18 17-48-46.png captured'.
      ```

## E. Verify (tab 2, and tab 1 where a step says so)

- [x] **E1. The queue: both parked issues, with how long ago each was updated.** Click `Verify` in the
      side bar.
      Pass:
      - The left column is headed `FIXED · WAITING FOR YOU · 2` and lists the C2 issue, then the
        B2 issue. Each row has its id, a severity badge, `updated Nm ago`, the title and
        `<user>_dashboard`.
      - The first row is open on the right, and the address ends in `?id=` and its id.
      <!-- src: web/src/verify/VerifyScreen.tsx queueTitle, QueueRow ("updated " + ago + " ago"), firstPick setQuery({id}); web/src/verify/model.ts QUEUE_SORTS default "updated" newest first -->
      Fail: a parked issue is missing, or no issue is open. Paste the header.
      > Expected, do not report: `updated 0m ago` (or a few minutes). The brain keeps no time of
      > the fix, so the row shows when the ticket was last written, and the park's note is that
      > write. Any later note moves it again (ruling R-D34).
      > Expected, do not report: the top bar shows a Back button. It goes back to the page you came
      > from, as the browser's Back does, since you came through the side bar.
      > <!-- src: web/src/shell/back.tsx BackButton (shown when there is an in-app entry to go back to), goBack (history.back); web/src/shell/Shell.tsx navigateIfNew -->

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: Verify header 'FIXED · WAITING FOR YOU · 7'; rows 'DASH-D1-070 | MAJOR | updated 1m ago | C2 failed: Fail this step on purpose. | <user>_dashboard', then 'DASH-D1-069 | MINOR | updated 2m ago | CL06 test issue: ... | <user>_dashboard', then the 5 existing parked issues (061, 059, 060, 057, 056, updated 15h to 18h ago); 070 open on the right, address '?id=DASH-D1-070'; a Back button shows. Data note: 7, not 2, because of those 5 existing parked issues.
      ```
- [x] **E2. The queue's sorts.** Open the sort select under the header and choose `Severity`, then
      `Least recently updated`.
      Pass:
      - The options are `Last updated`, `Date reported`, `Severity`, `Least recently updated`,
        `Project`.
      - With `Severity` the C2 issue is first and the address holds `sort=severity`.
      - With `Least recently updated` the B2 issue is first (you parked it first). Resting the mouse
        on the arrow button beside the select shows `Least recent first`.
      - The issue open on the right does not change through either sort.
      <!-- src: web/src/verify/model.ts QUEUE_SORTS; web/src/screens/sort.tsx DirButton compact (IconButton label = the direction text); VerifyScreen.tsx firstPick written to the URL (DASH-D1-010 F13) -->
      Fail: another order, or the open issue switches. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: options 'Last updated', 'Date reported', 'Severity', 'Least recently updated', 'Project'; Severity: address '...&sort=severity', order 059, 070, ... 069 (070 is first of the two test issues; existing major DASH-D1-059 sits above it); Least recently updated: 069 above 070, arrow button label/title 'Least recent first'; the open issue stayed DASH-D1-070 through both. Data note: the 5 existing parked issues sort around the two.
      ```
- [x] **E3. The queue's chips.** Click the filter button beside the sort (three lines), click
      `+ MAJOR`, then remove it with its `×`.
      Pass: with `major` only the C2 row is left, the header reads `FIXED · WAITING FOR YOU · 1 OF 2`,
      and the address holds `severity=major`. After the removal both rows are back.
      <!-- src: web/src/verify/VerifyScreen.tsx QueueHead (filter button, FilterRow), queueTitle "N of M"; model.ts queueFilters -->
      Fail: both rows stay, or the count is wrong. Paste the header.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: filter button, + MAJOR -> header 'FIXED · WAITING FOR YOU · 2 OF 7', address '...&severity=major', rows DASH-D1-059 and DASH-D1-070 (no 069); after its x the header read '· 7' and all 7 rows were back. Data note: existing major DASH-D1-059 also stays, so '1 OF 2' reads '2 OF 7' on today's data.
      ```
- [x] **E4. Open the first issue: BEFORE and AFTER side by side.** Click the B2 row.
      Pass:
      - The right reads `DASH-D1-NNN · FIXED` with your B2 id, then the title in large green
        capitals, and an `OPEN ISSUE` button.
      - `SIDE BY SIDE` is lit.
      - Left is a `BEFORE` pane with a purple tag and a purple border, showing the A2 screenshot.
      - Right is an `AFTER` pane with a green tag and a green border, showing the D3 screenshot.
      <!-- src: web/src/verify/VerifyScreen.tsx Detail (fixed-in label, no session -> "fixed"); CompareView.tsx TAG/EDGE purple and phosphor -->
      Fail: a pane is empty or shows the wrong picture. Say which.
      > Expected, do not report: `· FIXED` with no session name. "Fixed in" names a Claude session
      > only when a session mentioned the ticket, and none has.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: B2 row -> 'DASH-D1-069 · FIXED', heading 'CL06 TEST ISSUE: THE CLOCK WRAPS UNDER THE TITLE' (uppercase, rgb(148,224,137) green), 'OPEN ISSUE' button; SIDE BY SIDE aria-pressed=true; BEFORE pane border 2px rgb(108,94,181) with tag BEFORE on the same purple, image 'Before: Screenshot from 2026-10-18 17-38-37.png' (A2); AFTER pane border 2px rgb(148,224,137) with tag AFTER green, image 'After: Screenshot from 2026-10-18 17-48-46.png' (D3). Evidence: evidence/06-2026-10-17_captures-issues-verify-manual-tests/E4.png
      ```
- [x] **E5. The after screenshot was picked for you, and the select lists the others.** Look at the
      `AFTER SCREENSHOT` select, open it, and choose the `cl06-drop.png` entry.
      Pass:
      - Before you choose, it reads the D3 screenshot as `YYYY-MM-DD HH:MM · Screenshot from … · new`.
      - The list starts `None yet` and holds every screenshot but the A2 one. Unassigned ones end
        ` · new`; the C1 screenshot (attached to C2) does not.
      - After the choice, the AFTER pane shows the `cl06-drop.png` picture.
      - Choosing the D3 screenshot again brings it back.
      <!-- src: server/routes/issues.py get_after (newest unassigned capture after the before screenshot, R-D31); web/src/verify/model.ts afterOptions (before left out, " · new") -->
      Fail: another default, or the A2 screenshot is listed. Paste the select's text.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: select read '2026-10-18 17:48 · Screenshot from 2026-10-18 17-48-46.png · new'; list starts 'None yet', has no A2 entry, C1 entry '2026-10-18 17:44 · Screenshot from 2026-10-18 17-44-16.png' (no ' · new'), the others end ' · new'; choosing cl06-drop.png made the AFTER image 'After: cl06-drop.png'; choosing D3 again brought it back.
      ```
- [x] **E6. The slider.** Click `SLIDER`, then drag across the picture from left to right and back.
      Pass:
      - The address holds `view=slider`.
      - One frame shows BEFORE on the left of a 2 px green line and AFTER on its right, and the
        mouse pointer is a left-right arrow.
      - The line follows the mouse, uncovering more of one picture or the other.
      - `SIDE BY SIDE` puts the two panes back, and `view=` leaves the address.
      <!-- src: web/src/verify/CompareView.tsx (clipPath sliderClip(pos) = inset(0 0 0 X%), divider, range input cursor ew-resize) -->
      Fail: the line does not move, or the pictures do not change. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: SLIDER -> address '...&view=slider'; one frame with BEFORE (A2) under an AFTER clip (D3), divider 2px rgb(148,224,137) at 50%, range input cursor 'ew-resize'; a mouse drag at 10/30/60/90/50/20% moved the divider to 9%/30%/60%/91%/50%/19% with clip-path inset(0 0 0 X%) following; SIDE BY SIDE brought both panes back and 'view=' left the address. How smooth it feels is yours to judge.
      ```
- [x] **E7. What should be true now, and what Claude changed.** Look at the two cards under the select.
      Pass: `WHAT SHOULD BE TRUE NOW` shows `The clock stays on one line.` and the three to five repro
      steps in order. `WHAT CLAUDE CHANGED` reads `No session recorded`.
      <!-- src: web/src/verify/VerifyScreen.tsx Detail cards, NO_SESSION -->
      Fail: other text. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: 'WHAT SHOULD BE TRUE NOW' -> 'The clock stays on one line.' then 'Open the Issues screen', 'Open the issue', 'Look at the clock beside the title' (3 steps; B11 not done here); 'WHAT CLAUDE CHANGED' -> 'No session recorded'.
      ```
- [x] **E8. Still broken, with what you see.** Type `CL06: still wraps in the after screenshot` in
      `STILL BROKEN? WHAT YOU SEE NOW` and press `STILL BROKEN`.
      Pass: a yellow toast `DASH-D1-NNN reopened` with your B2 id. The B2 row leaves the queue, the
      header reads `FIXED · WAITING FOR YOU · 1`, and the C2 issue opens on the right.
      <!-- src: web/src/verify/VerifyScreen.tsx onVerdict toast(id + " reopened", "warn"), nextAfter; server/routes/issues.py verify_issue still broken -->
      Fail: a red box under the buttons (paste it), or the issue stays in the queue.
      > Expected, do not report: the C2 issue's after screenshot is the D3 one too. The newest
      > unassigned screenshot after an issue's own one is offered to every issue (ruling R-D31,
      > accepted limit). Change the select when it is not the right one.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: text typed, STILL BROKEN -> toast 'DASH-D1-069 reopened', 069 left the queue, header 'FIXED · WAITING FOR YOU · 6' (5 existing + C2), DASH-D1-070 opened on the right, no red box. Data note: '· 1' reads '· 6' on today's data.
      ```
- [x] **E9. The issue is open again, the text tops Actual, and the attempts rose.** Click `Issues`
      and open the B2 issue.
      Pass:
      - The status badge reads `OPEN`.
      - `ACTUAL` starts `CL06: still wraps in the after screenshot`, then a blank line, then
        `The clock wraps under the title.`
      - Under Context, the meter reads `SPEND ON THIS ISSUE · 2 ATTEMPTS`.
      - `SESSION HISTORY · 1` shows one entry: `Verify`, the time, a red `STILL BROKEN` badge and
        your text.
      <!-- src: server/routes/issues.py verify_issue (actual = text + "\n\n" + old), fix_rounds (1 + still broken notes), note_entries; web/src/issues/IssueSpend.tsx Meter label, HistoryEntry -->
      Fail: the status, Actual, attempts or history differ. Paste what differs.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: B2 issue: row badge 'OPEN', Status 'Open'; ACTUAL 'CL06: still wraps in the after screenshot\n\nThe clock wraps under the title.'; meter 'SPEND ON THIS ISSUE · 2 ATTEMPTS'; 'SESSION HISTORY · 1' with one entry 'Verify | 2026-10-18 17:49 | STILL BROKEN | CL06: still wraps in the after screenshot'.
      ```
- [x] **E10. Park the first issue again.** This is Claude's second try:
      ```
      cd ~/projects/<user>_mind && ID=$(venv/bin/<user> ticket list --target <user>_dashboard --type bug --query "CL06 test issue" | awk '$1 ~ /^DASH-/ {print $1; exit}') && [ -n "$ID" ] && echo "ID=$ID" && venv/bin/<user> ticket update --id "$ID" --status pending_user_verification --note "CL06 E10: parked again after Still broken" | head -1
      ```
      Pass: `ID=DASH-D1-NNN` with your B2 id, then `OK DASH-D1-NNN updated`.
      Fail: a line starting `ERROR`. Paste the output.

      **Seen:**
      ```
      [agent] PASS: sandbox brain: 'ID=DASH-D1-069' then 'OK DASH-D1-069 updated'.
      ```
- [x] **E11. Verified, with what you see.** Click `Verify`, then the B2 row (back in the queue). Type
      `CL06: the clock fits on one line now` in the input and press `VERIFIED`.
      Pass: a toast `DASH-D1-NNN verified` with your B2 id. The B2 row leaves the queue, and the C2
      issue opens on the right.
      <!-- src: web/src/verify/VerifyScreen.tsx onVerdict toast(id + " verified"); server/routes/issues.py verify_issue verified (done, user_confirmed = the text) -->
      Fail: a red box under the buttons (paste it), or a toast with another id.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: Verify, B2 row, text typed, VERIFIED -> toast 'DASH-D1-069 verified', 069 left the queue, DASH-D1-070 opened on the right, no red box.
      ```
- [x] **E12. The ticket is Done with your words.**
      ```
      cd ~/projects/<user>_mind && ID=$(venv/bin/<user> ticket list --target <user>_dashboard --type bug --query "CL06 test issue" | awk '$1 ~ /^DASH-/ {print $1; exit}') && [ -n "$ID" ] && venv/bin/<user> ticket read --id "$ID" | sed '/^{$/,$d' | grep -E '\[BUG\]|CLOSURE CONFIRMED|Verified in the dashboard'
      ```
      Pass: three lines:
      - `DASH-D1-NNN  [BUG]  DONE  priority:medium` with your B2 id;
      - `[…] CLOSURE CONFIRMED BY USER (verbatim): "CL06: the clock fits on one line now"`;
      - `[…] Verified in the dashboard (YYYY-MM-DD HH:MM): CL06: the clock fits on one line now`,
        the time in UTC.
      <!-- src: <user>_mind src/utils/agent_skills/tickets/ticket_read.py header line; ticket_db.py "CLOSURE CONFIRMED BY USER (verbatim): "; server/routes/issues.py verify_issue VERIFIED_NOTE + " (" + _stamp() + "): " -->
      Fail: another status, or no `Verified in the dashboard` line. Paste the output.

      **Seen:**
      ```
      [agent] PASS: sandbox brain: '  DASH-D1-069  [BUG]  DONE  priority:medium' / '[2026-10-18 21:49:49] CLOSURE CONFIRMED BY USER (verbatim): "CL06: the clock fits on one line now"' / '[2026-10-18 21:49:49] Verified in the dashboard (2026-10-18 21:49): CL06: the clock fits on one line now' (UTC; local clock read 17:49).
      ```
- [x] **E13. The history: order and Result chips.** Click `Issues`, open the B2 issue, and scroll to
      `SESSION HISTORY`.
      1. Look at the order.
      2. Click the `NEWEST FIRST` button.
      3. Click `+ STILL BROKEN · 1`, then remove it.

      Pass:
      - The header reads `SESSION HISTORY · 2`.
      - Newest first: a green `VERIFIED` entry with your E11 text above the red `STILL BROKEN`
        entry. The status badge reads `DONE`.
      - After 2: the button reads `OLDEST FIRST`, the two entries swap, and the address holds
        `hist.order=asc`.
      - After 3: only the Still broken entry is left, the address holds `hist.result=`, and
        removing the chip brings both back.
      - The chips read `+ WORKED ON · 0`, `+ VERIFIED · 1`, `+ STILL BROKEN · 1`.
      <!-- src: web/src/issues/IssueSpend.tsx SessionHistory (HISTORY_KEY hist.order, HISTORY_RESULTS hist.result with counts), NODE_COLOR, RESULT_TONE -->
      Fail: one entry only, the wrong order, or the chips filter nothing. Paste the header and the
      first entry.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: header 'SESSION HISTORY · 2'; chips '+ WORKED ON · 0', '+ VERIFIED · 1', '+ STILL BROKEN · 1'; NEWEST FIRST: 'VERIFIED ... CL06: the clock fits on one line now' above 'STILL BROKEN ...'; status DONE; button -> 'OLDEST FIRST', entries swapped, address 'hist.order=asc'; + STILL BROKEN -> only that entry, address 'hist.result=still+broken'; its x brought both back. Green/red colours not judged.
      ```
- [x] **E14. Attempts now tell the two issues apart.** With the B2 issue still open, choose `Attempts`
      in the list's `SORT` (`MOST FIRST`).
      Pass: the B2 issue is above the C2 issue. The meter on the right reads
      `SPEND ON THIS ISSUE · 2 ATTEMPTS`; C2 has 1.
      <!-- src: server/routes/issues.py fix_rounds (B: 1 + 1 still broken; C: parked, no notes -> 1); web/src/issues/model.ts ISSUE_SORTS attempts -->
      Fail: C2 is first. Paste the two rows' lines.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: SORT Attempts, 'MOST FIRST': DASH-D1-069 first, DASH-D1-070 second; meter 'SPEND ON THIS ISSUE · 2 ATTEMPTS'. (The side bar's Issues drops the project chip, so this list held every project's issues.)
      ```
- [x] **E15. The circle limit dialog.** On the B2 issue, type the line on the right of the meter's
      total (`LIMIT: …`) in this step's Evidence box. Click it.
      Pass: a dialog `CIRCLE LIMIT · SIMPLEX_DASHBOARD` with the line
      `An issue of this project is circling once it reaches either number. Tokens count the main sessions only.`,
      and two fields, `ATTEMPTS` and `TOKENS` (`k`), holding the numbers of that line.
      <!-- src: web/src/issues/IssueSpend.tsx LimitDialog, limitLabel "Limit: N attempts · Nk tokens" -->
      Fail: no dialog, or other numbers. Paste the dialog's numbers.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: limit line 'LIMIT: 3 ATTEMPTS · 80K TOKENS'; click -> dialog 'CIRCLE LIMIT · SIMPLEX_DASHBOARD' with 'An issue of this project is circling once it reaches either number. Tokens count the main sessions only.', ATTEMPTS '3', TOKENS '80' (k).
      ```
- [x] **E16. Lower the limit to 2 attempts: the issue is circling.** Set `ATTEMPTS` to `2` and press `SAVE`.
      Pass:
      - The limit line reads `LIMIT: 2 ATTEMPTS · …K TOKENS`.
      - A dashed yellow box with `GOING IN CIRCLES?`,
        `2 attempts and 0k main tokens. Try “Investigate only” before another fix.` and a
        `USE INVESTIGATE ONLY` button.
      - The B2 row in the list now ends `· circling` in yellow. The C2 row (1 attempt) does not.
      <!-- src: web/src/issues/IssueSpend.tsx SpendBody circling-box; server/routes/issues.py circling (attempts >= limit.attempts); IssuesScreen.tsx issue-spend-line " · circling" -->
      Fail: no box, or C2 also reads circling. Paste the limit line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: ATTEMPTS 2, SAVE -> 'LIMIT: 2 ATTEMPTS · 80K TOKENS'; box 'GOING IN CIRCLES? | 2 attempts and 0k main tokens. Try “Investigate only” before another fix. | USE INVESTIGATE ONLY'; B2 row '0k tokens · 0 sessions · circling' (circling text rgb(227,210,127)); C2 row has no circling. Evidence: evidence/06-2026-10-17_captures-issues-verify-manual-tests/E16.png
      ```
- [x] **E17. The Circling chip, and Use Investigate only.** Click `FILTERS` in the list's toolbar,
      click `+ CIRCLING` in the `CIRCLING` group, and click `FILTERS` again to fold the groups. Then
      remove the `CIRCLING: Circling` tag beside the button with its `×`. Then click
      `USE INVESTIGATE ONLY`.
      Pass:
      - With the chip only the B2 issue is listed, the address holds `circling=yes`, and the
        button reads `FILTERS · 1` with the tag `CIRCLING: Circling` beside it.
      - After the `×`, both issues are listed again.
      - After the button, the packet's `TEMPLATE` reads `Investigate only` and its text starts
        `Investigate the issue below.`
      <!-- src: web/src/issues/model.ts issueFilters circling ("Circling", value yes); web/src/issues/IssuesScreen.tsx Filters button, ChosenTags while folded; web/src/screens/filters.tsx ChosenTags; IssueSpend.tsx onTemplate(investigate) -->
      Fail: both issues stay listed, the chip cannot be found (open `FILTERS` first), or the
      template does not change. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: FILTERS, + CIRCLING, fold -> address 'circling=yes', button 'FILTERS · 1', tag 'CIRCLING: Circling'; B2 listed, C2 not; x -> both back; USE INVESTIGATE ONLY -> TEMPLATE 'Investigate only', text 'Investigate the issue below. ...'. Data note: other circling issues are listed too (DASH-D1-059 plus 9 of other projects, as the side bar's Issues had dropped the project chip), so 'only the B2 issue' does not hold on today's data.
      ```
- [x] **E18. Put the limit back.** Click the limit line again, set both fields back to the numbers in
      E15's Evidence box, and press `SAVE`.
      Pass: the limit line reads exactly as you wrote it down. The dashed box is gone, and the B2
      row no longer reads `· circling`.
      Fail: the box stays. Paste the limit line.
      > Expected, do not report: if your limit was the default 3 attempts and 80k tokens, it is now
      > stored for `<user>_dashboard` with the same numbers, and it reads and works the same.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: fields set back to 3 and 80, SAVE -> 'LIMIT: 3 ATTEMPTS · 80K TOKENS' (equal to the E15 line), circling box gone, B2 row no longer reads circling. Sandbox settings.json now stores <user>_dashboard {attempts 3, tokens_k 80}.
      ```
- [x] **E19. The failed step, and Open step goes to it.** Click `Verify`. Under
      `FAILED STEPS TO RE-RUN`, find the `C2` row. In tab 1, first check the runner's badge reads
      `SAVED`. Then in tab 2 press `OPEN STEP` on the C2 row.
      Pass:
      - The row reads `C2` in red, `Fail this step on purpose.`, and
        `<user>_dashboard · 06-2026-10-17_captures-issues-verify-manual-tests.md`.
      - Open step opens this checklist in tab 2, scrolled so that C2's card sits just below the
        toolbar.
      - The address ends in the checklist's name, with no `?step=` left.
      <!-- src: server/routes/verify.py failed_steps; web/src/verify/VerifyScreen.tsx StepRow (Open step: runnerPath + ?step=); web/src/checklist/ChecklistRunner.tsx STEP_KEY effect (jump, then the key dropped) -->
      Fail: no C2 row, or the runner opens at the top. Say which.
      > Do not mark anything in tab 2's runner. Press Back to return to Verify.
      > Expected, do not report: if you failed any other step of a pending checklist for real, it
      > is listed here too.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: runner tab badge 'SAVED'; Verify 'FAILED STEPS TO RE-RUN · 1', row 'C2' (bg rgb(231,131,122), red) 'Fail this step on purpose.' '<user>_dashboard · 06-2026-10-17_captures-issues-verify-manual-tests.md'; OPEN STEP opened the runner, address ends in the checklist's name with no ?step=, C2's card top at y=181 just below the sticky toolbar (bottom y=165). Evidence: evidence/06-2026-10-17_captures-issues-verify-manual-tests/E19.png
      ```
- [ ] **E20. Passes now, then reload tab 1.** Do not tick this step until the end of it.
      1. In tab 2 press `PASSES NOW` on the C2 row.
      2. Go to tab 1 and press F5 before marking anything.
      3. Find C2, then tick this step.

      Pass:
      - A toast `C2 now passes`. The row leaves, and the section reads
        `FAILED STEPS TO RE-RUN · 0` and `No failed steps in the pending checklists`.
      - After F5, C2 shows `PASS` lit, your text kept under `EVIDENCE`, and the C2 id chip.
      <!-- src: web/src/verify/model.ts passNow (the runner's marks PUT, state pass, fp/seen/issue kept); VerifyScreen.tsx pass() toast(step_id + " now passes"), STEPS_EMPTY; web/src/checklist/StepCard.tsx (label "Evidence" when not failed) -->
      Fail: an error toast (paste it), or C2 still shows `FAIL` after F5.
      > Why F5 first: the runner does not hear about Passes now. A mark made in tab 1 before the
      > reload would save its older copy and put C2 back to FAIL (see Known limits).

      **Seen:**
      ```
      [agent] FAIL (CHECKLIST STALE): PASSES NOW -> toast 'C2 now passes', 'FAILED STEPS TO RE-RUN · 0', 'NO FAILED STEPS IN THE PENDING CHECKLISTS'; after reloading the runner tab C2 shows PASS lit (Fail off), label 'EVIDENCE', text kept. But no DASH-D1-070 chip: the mark keeps issue 'DASH-D1-070' (data/marks), yet StepCard.tsx renders the issue chip only on a failed step ({st === "fail" && <StepIssue .../>}, the same at 3e00210 and before ac9c485), so the chip the step expects never shows on a pass.
      ```

## F. Cleanup (tab 2, then the terminal)

- [x] **F1. Close the second issue as Won't fix.** Click `Issues`, open the C2 issue, and choose
      `Won't fix...` in its `STATUS` select. Type `CL06 test issue, nothing to fix` and press `WON'T FIX`.
      Pass: a dialog `WON'T FIX DASH-D1-NNN` with the line
      `Why will this not be fixed? The reason is kept in the ticket's notes.` and a `REASON` field,
      and `WON'T FIX` greyed until you type. After it, the dialog closes and the status badge reads
      `WON'T FIX`.
      <!-- src: web/src/issues/IssueEditor.tsx WontFixDialog, WONT_FIX_LINE, statusOptions ("Won't fix..."); server/routes/issues.py _status wont_fix (reason as user_confirmed) -->
      Fail: a red line under Reason (paste it).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401: C2 issue, Status 'Won't fix...' -> dialog 'WON'T FIX DASH-D1-070' with 'Why will this not be fixed? The reason is kept in the ticket's notes.' and REASON; WON'T FIX disabled until typing, enabled after; after it the dialog closed and the row badge and Status read 'WON'T FIX'.
      ```
- [x] **F2. The Verify queue is empty.** Click `Verify`.
      Pass: `FIXED · WAITING FOR YOU · 0`, the line
      `Nothing to re-test. Issues land here when Claude marks them fixed.`, and on the right
      `RE-TEST QUEUE IS EMPTY`.
      <!-- src: web/src/verify/VerifyScreen.tsx QUEUE_EMPTY, DETAIL_EMPTY -->
      Fail: an issue is still listed. Paste its id.

      **Seen:**
      ```
      [agent] For you: in the sandbox both test issues left the queue (no 069 or 070 row), but the header read 'FIXED · WAITING FOR YOU · 5' with DASH-D1-061 open on the right, because 5 existing <user>_dashboard issues (061, 059, 060, 057, 056) are parked awaiting you. Your live queue has the same 5 unless you settle them first, so the empty-queue lines will not show either.
      ```
- [x] **F3. Both tickets are closed.**
      ```
      cd ~/projects/<user>_mind && venv/bin/<user> ticket list --target <user>_dashboard --all --query "CL06" | grep -E "DASH-" ; venv/bin/<user> ticket list --target <user>_dashboard --all --query "failed: Fail this step on purpose" | grep -E "DASH-"
      ```
      Pass: one row with your B2 id and `done`, and one row with your C2 id and `wont_fix`.
      Fail: an `open` or `pending_user_verification` row. Paste the rows.
      > Expected, do not report: the C2 issue can show in the first list as well, because its
      > description quotes this checklist's text. Each id has the same status in both lists.

      **Seen:**
      ```
      [agent] PASS: sandbox brain: first list 'DASH-D1-070 bug wont_fix high user_report ...' and 'DASH-D1-069 bug done medium user_report ... CL06 test issue: ...' (070 matches 'CL06' through its description, as the step's callout says); second list 'DASH-D1-070 bug wont_fix ...'. No open or pending row.
      ```
- [x] **F4. The test screenshots go to the Trash.** Click `Captures`. Delete each of these five cards with
      its trash icon, then `MOVE TO TRASH`:
      - the A2 screenshot;
      - `Pasted …` from A3;
      - `cl06-drop.png`;
      - the C1 screenshot;
      - the D3 screenshot.

      Pass:
      - Each dialog is titled `DELETE CAPTURE` and has at least one line starting
        `Moved to the trash:` (the dialog's body keeps its case; only the title and buttons are
        uppercase).
      - The A2 and C1 dialogs also read `Attached to DASH-D1-NNN: the attachment goes with it.`
      - Each delete toasts `<name> moved to the trash`, and the five cards are gone.
      <!-- src: web/src/captures/CapturesScreen.tsx DeleteCaptureDialog (DELETE_TITLE, MOVED_TO_TRASH, "Attached to "), deleted() toast -->
      Fail: an error in a dialog, or a card stays. Paste the error.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4401 (server run with XDG_DATA_HOME=$SB/xdg, so the sandbox Trash was used, not yours): each of the 5 dialogs titled 'DELETE CAPTURE' with a 'Moved to the trash: <sandbox path>' line; the A2 dialog read 'Attached to DASH-D1-069: the attachment goes with it.', the C1 dialog 'Attached to DASH-D1-070: the attachment goes with it.'; toasts 'Screenshot from 2026-10-18 17-38-37.png moved to the trash', 'Pasted 17:38:46.png moved to the trash', 'cl06-drop.png moved to the trash', 'Screenshot from 2026-10-18 17-44-16.png moved to the trash', 'Screenshot from 2026-10-18 17-48-46.png moved to the trash'; all 5 cards gone; the 5 files are in $SB/xdg/Trash/files.
      ```
- [x] **F5. Remove the scratch folder.**
      ```
      rm -r ~/dashboard-test && ls ~/dashboard-test
      ```
      Pass: `ls: cannot access '/home/<user>/dashboard-test': No such file or directory`.
      Fail: an `rm:` error. Paste it.
      > Expected, do not report: `ls` prints its "cannot access" line on purpose. It proves the
      > folder is gone.

      **Seen:**
      ```
      [agent] PASS: run on the sandbox folder: rm -r $SB/dashboard-test && ls $SB/dashboard-test -> 'ls: cannot access '<sandbox>/dashboard-test': No such file or directory'. A live run needs its own cleanup of ~/dashboard-test.
      ```

When everything is marked, close tab 2 and press `SEND BACK` in tab 1.

---

## Known limits

**Accepted on the tickets** (copied from DASH-D1-009, DASH-D1-010 and the rulings):
- **Two tabs saving the same issue** at the same moment: the later save wins (DASH-D1-009 F6).
- **The after screenshot is a guess.** It is the newest unassigned screenshot taken after the
  issue's own one, so one screenshot can be offered to several issues (ruling R-D31, accepted as a
  limit). You change the select.
- **"Updated", not "fixed".** The brain keeps no time of the fix. The Verify queue shows when the
  ticket was last written, which any note moves (ruling R-D34).
- **Circling at the default limit.** At 80k main-session tokens about 30% of this machine's
  tickets read as circling. A ticket closed from the CLI without Verify reads as 0 rounds
  (DASH-D1-010 F9).
- **An Area with a comma:** An area whose name holds a comma cannot be chosen as a filter chip
  (DASH-D1-009 F8).

**Fixed since this checklist was first written:**
- **Back on Verify** shows only when there is a page to go back to (DASH-D1-010 F21; E1).
- **A failed Verify note:** the warning toast now says the attempt count will not include that
  round (DASH-D1-010 F6; covered by tests only, below).
- **The Issues toolbar** is one row, its chip groups folded behind `FILTERS` (DASH-D1-009 F9,
  fixed as DASH-D1-043; C6, E17).
- **Pins changed outside the dashboard** (through the CLI) no longer leave the old pinned copy
  in the packet (DASH-D1-009 F23).

**What this run leaves behind:**
- **Pinned copies stay.** `data/issues/<B2 id>-pins.png` stays after the issue is closed, and both
  closed tickets still name their deleted screenshots.
- **Your circle limit** is now stored for `<user>_dashboard` with the numbers you put back (E18).

**Not covered here:**
- **Run this checklist once.** The commands in D1, D2, E10 and E12 find the test issues by their
  titles. On a second run they can find the first run's closed tickets.
- **Passes now with the runner open elsewhere.** Fixed at befe668: an open runner tab now takes a
  mark changed elsewhere within about 5 s and shows a toast naming the step. E20 still reloads
  first; the reload is harmless.
- **Covered by tests only:**
  - the 409 refusal when a ticket has open findings, its sentence and the `Full refusal text`
    disclosure;
  - the warning toast when the Verify note cannot be written;
  - the Spend line when the conversation history is older than the token measure (`Spend is not
    shown: …`);
  - a screenshot deleted from Captures while its issue is open (`SCREENSHOT MISSING` with Clear).
- **Not built:** the Send buttons wait for the Claude runner (DASH-D1-037).
- **Not covered by this checklist:** Captures Delete, Duplicate, drag and the capture filters
  (checklists 02 and 04). Attaching a screenshot from a Captures card's select (with its Replace
  dialog), `+ New issue from this`, and the Docs tab are not walked here either.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |
| `mkdir -p ~/dashboard-test && cp "$(ls -t ~/Pictures/Screenshots/*.png \| head -1)" ~/dashboard-test/cl06-drop.png` | A4: copies your newest screenshot to a scratch file for the drop |
| `venv/bin/<user> ticket list --target <user>_dashboard --query "…"` | B3, F3: lists the tickets whose title or description holds the text; writes nothing |
| `ID=$(… ticket list --type bug --query "…" \| awk …) && venv/bin/<user> ticket update --id "$ID" --status pending_user_verification --note "…"` | D1, D2, E10: finds a test issue's id and parks it with a note; writes that ticket only |
| `venv/bin/<user> ticket read --id "$ID" \| grep -E …` | E12: shows the ticket's status and its closure lines; writes nothing |
| `rm -r ~/dashboard-test` | F5: removes the scratch folder |

No step spends money and nothing is pushed. The dashboard writes the following, and nothing else:
- two tickets, through the brain's own functions (B, C, D, E, F);
- the screenshots' copies and attachments, and the pinned copy (A to D);
- the circle limit (E16, E18);
- this checklist's marks;
- five screenshots moved to the Trash (F4).
