# Checklist 06 re-test: the corrected C6 and E20, and B11 reworded

> **Waived by the user, 2026-10-19:** "i don't care about retesting but just archive i guess". No step below was run or ticked by the user; every box is left as it was. The `[agent]` evidence under eight steps is the agent's own check (sandbox, or read-only on the live dashboard).

Checklist 06 came back with three steps open. C6 and E20 quoted values that are out of date (the
app works; the text was wrong), and B11 read as if there were a Next button to click. This file
asks the same three things again, with the text corrected. Steps an agent already checked carry
its evidence, starting `[agent]`: read it and tick the box if you accept it.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-19_captures-issues-verify-retest-manual-tests_reviewed.md`. DASH-D1-010 and
DASH-D1-019 close only on your marks of section A, DASH-D1-065 on B1, DASH-D1-034 on C1 and C2, DASH-D1-029 on D1, DASH-D1-043 on E1, DASH-D1-031 on F1; A3 is DASH-D1-069 (deferred).

**Verified against:** 369f323 (code unchanged since 63a9a40; sections B to F added 2026-10-19)
**Covers:** web/src/issues/IssuesScreen.tsx, web/src/screens/filters.tsx, web/src/checklist/StepCard.tsx, web/src/issues/ReproSteps.tsx, web/src/issues/model.ts, web/src/screens/boardProfiles.tsx, web/src/screens/memoryReview.tsx, web/src/notes/NotesScreen.tsx, web/src/screens/BoardScreen.tsx, web/src/rounds/RoundsScreen.tsx
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries this code, served by a dashboard started after it.

## Prerequisites

- [ ] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd ~/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: `develop`, then `63a9a40` or a later commit.
      Fail: another branch. Paste both lines.

- [ ] **P2. The dashboard is restarted.** This matters this time: on 2026-10-19 your running
      dashboard server was the one started at 01:48 on 2026-10-18, older than several fixes these
      checklists test, while its pages came from a newer build (the Issues page read
      `0 OF 0 ISSUES` because of it). In the terminal where `<user>-dashboard` runs, press
      Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: find its terminal and stop it there first). Paste the output.

---

## A. The three steps

- [ ] **A1. Issue filters count and fold (corrected C6).** Open this address:
      ```
      http://127.0.0.1:4317/review/issues?project=<user>_dashboard
      ```
      1. Write down the count line under the toolbar: `N OF M ISSUES · BUGS YOU REPORTED`.
         M is every bug you reported, in every project; the project choice is one of the filters,
         so it narrows N, not M. Write M here: ____
      2. Click `FILTERS`, click `+ MAJOR` in `SEVERITY`, then click `FILTERS` again to fold the groups.
      3. Remove the `SEVERITY: major` tag beside the button with its `×`.

      Pass:
      - At the start the button reads `FILTERS · 1` and the tag beside it `PROJECT: <user>_dashboard`.
      - After step 2 it reads `FILTERS · 2` with both tags, only major issues are listed, the
        address holds `severity=major`, and the count line still ends `OF M ISSUES` with the same M.
      - After step 3 it reads `FILTERS · 1` again and the list is back to N rows.
      <!-- src: web/src/issues/IssuesScreen.tsx countLine(list.length, all.length), the Filters button "Filters" + (set ? " · " + set : ""); web/src/screens/filters.tsx ChosenTags -->
      Fail: M changes when a chip is set, the button count is off, or no tag shows while folded.
      Paste the count line and the toolbar.
      > Expected, do not report: `FILTERS · 1` before you choose anything. The project in the
      > address counts as a chosen filter (true since 3e00210). Old C6 said `FILTERS` and `1 OF 2`.

      **Evidence:**
      ```
      [agent] PASS: headless Chrome 1440x900 on a fresh sandbox copy at 63a9a40 (port 4401), /review/issues?project=<user>_dashboard: start '6 OF 179 ISSUES · BUGS YOU REPORTED', button 'FILTERS · 1'. After FILTERS, + MAJOR, FILTERS: address '?project=<user>_dashboard&severity=major', 'FILTERS · 2', tags 'SEVERITY: major ×' and 'PROJECT: <user>_dashboard ×', count '2 OF 179 ISSUES' (M unchanged; DASH-D1-059 first). After the x on the severity tag ('Remove Severity major'): 'FILTERS · 1', '6 OF 179 ISSUES'. Your M will differ from 179 (your own data); it only has to stay the same.
      ```

- [ ] **A2. A passed step shows no issue chip (corrected E20).** The runner draws a step's issue
      chip only while the step is failed; once Verify's `PASSES NOW` turns it to pass, the chip
      goes, and the issue link stays in the saved mark (Verify and Rounds still use it).
      ```
      cd ~/projects/<user>_dashboard && grep -c 'st === "fail" && <StepIssue' web/src/checklist/StepCard.tsx
      ```
      Pass: `1`.
      <!-- src: web/src/checklist/StepCard.tsx line 131, {st === "fail" && <StepIssue .../>} -->
      Fail: `0` (the chip rule changed: then the chip may show on passed steps; say what you see).
      > The rest of old E20 (the `C2 now passes` toast, `FAILED STEPS TO RE-RUN · 0`, PASS lit with
      > the text kept after F5) passed in the agent run on 2026-10-18; only the chip line was wrong.

      **Evidence:**
      ```
      [agent] PASS: in ~/projects/<user>_dashboard at 63a9a40 the command printed:
      1
      ```

- [ ] **A3. Dictate (B11, reworded).** You need Chrome with a microphone. Nothing is saved: a new
      issue stays a draft in this browser until you press `SAVE`, and this step never does.
      1. On the Issues page click `NEW ISSUE`.
      2. Under `REPRO STEPS` click `DICTATE`. Allow the microphone if Chrome asks.
      3. Speak this sentence aloud, as one sentence. It is only words to say; there is no Next
         button on the page: **"open the board then click the next button"**
      4. Click `STOP DICTATION`.

      Pass: one of these three.
      - Two new steps, `1. Open the board` and `2. Click the next button`. The word "next" inside
        the sentence must not split it (ruling R-D26).
      - Or a yellow toast `Dictation is not available in this browser`.
      - Or a toast starting `Dictation stopped:`, such as `Dictation stopped: network` (Brave and
        Chromium have the speech interface but no speech service).
      <!-- src: web/src/issues/ReproSteps.tsx toggleRec (DICTATION_UNAVAILABLE, "Dictation stopped: " + e.error); web/src/issues/model.ts splitDictation (splits on "then", and on "next" only at the start or after "and") -->
      Fail: the steps split as `Click the` and `Button`, or `DICTATE` does nothing and shows no
      toast. Write which browser you used.
      Clean up: remove the dictated steps with their `×` (`Remove step 1`, `Remove step 2`) and
      leave the page without pressing `SAVE`.

      **Evidence:**
      ```
      [agent] Deferred on your word 2026-10-19 (dictation is low priority; you use this computer through NoMachine, with no local microphone). Skip this step: it is tracked on DASH-D1-069, kept open, and DASH-D1-010 and DASH-D1-019 close without it.
      ```

---

## B. Board profiles (checklist 04, re-test of A7)

Added 2026-10-19 when checklist 04 came back with A7 open: after A6, `Critical` was already
chosen, so the `+ CRITICAL` chip A7 told you to click did not exist (DASH-D1-065 F8). This
version starts from a clean Board and cleans up after itself. It writes one profile to the
dashboard's `data/board-profiles.json` and deletes it again.

- [ ] **B1. A profile without a project keeps the project you are on (corrected A7).**
      1. Open `http://127.0.0.1:4317/board`. In `Project` choose `All projects`. If any chip is
         set, click `CLEAR ALL` (the button shows only while something is chosen).
      2. Click `+ CRITICAL`, then `SAVE AS PROFILE`.
      3. In the dialog type the name `all critical` and click `SAVE`.
      4. In `Project` choose `<user>_mind`. In the `PROFILES` menu choose `all critical`.
      5. Clean up: click `DELETE`, then `DELETE` in the dialog.

      Pass:
      - In step 3 the `Save the project with it` box is unticked and greyed (it cannot be ticked
        while `All projects` is chosen), and Save shows the toast `Profile all critical saved`.
      - After step 4 `Project` still reads `<user>_mind`, `Critical` is the only chip chosen, and
        the address holds `priority=critical`, `project=<user>_mind` and `profile=bp…`, with no
        other filter key.
      - After step 5 a toast `Profile all critical deleted`, `profile=` leaves the address, and the
        menu reads `No profile`.
      <!-- src: web/src/screens/boardProfiles.tsx SAVE_PROJECT (disabled without a chosen project), create: toast "Profile " + name + " saved", apply keeps the project when the profile saved none (R-D49), delete toast "Profile " + name + " deleted" -->
      Fail: the box can be ticked with All projects, applying `all critical` changes the project,
      or the profile stays after Delete. Paste the address.

      **Evidence:**
      ```
      [agent] PASS: headless Chrome 1440x900 on a fresh sandbox copy at 6e7be9c (port 4401, its own data/): /board opened on All projects with nothing chosen (CLEAR ALL not shown). + CRITICAL -> '/board?priority=critical'. SAVE AS PROFILE: 'Save the project with it' checked=false, disabled=true; name 'all critical', SAVE -> toast 'Profile all critical saved', address gained '&profile=bp20261019T061745-756286'. Project <user>_mind, then PROFILES 'all critical': Project select value '<user>_mind', address '/board?priority=critical&profile=bp...&project=<user>_mind'. DELETE: dialog 'Delete the profile all critical. The Board keeps its filters as they are.', DELETE -> toast 'Profile all critical deleted', address '/board?priority=critical&project=<user>_mind', menu 'No profile'; data/board-profiles.json back to [].
      ```

---

## C. Memory review (checklist 14, re-test of A2 and D3)

Added 2026-10-19 when checklist 14 came back with A2 and D3 open. Only one line of each was
wrong; everything else in them passed on 2026-10-18. Neither step below writes anything:
searching only changes the address, and a Save correction on unchanged text sends nothing.

- [ ] **C1. The search lists every entry holding the word (corrected A2).** Open:
      ```
      http://127.0.0.1:4317/memory?view=review
      ```
      Type `force-pushed` in `Search`.
      Pass: after a moment the address holds `q=force-pushed` and the list holds two rows, `#143`
      and `#132` (`2 TO REVIEW`): both entries contain the word, and the search ignores case. Old A2
      said only `#143`; #132 has held the word since 2026-07-16. Clear the box afterwards.
      <!-- src: web/src/screens/memoryReview.tsx reviewRows (q, case-blind) -->
      Fail: a row without the word, or a row with it missing. Paste the ids.
      > Expected, do not report: if you have already marked #143 or #132 Correct, that row has left
      > Needs review and only the other shows.

      **Evidence:**
      ```
      [agent] PASS: headless Chrome 1440x900 on a fresh sandbox copy of today's data (port 4401): /memory?view=review read '394 TO REVIEW'; typing force-pushed -> address '/memory?view=review&q=force-pushed', '2 TO REVIEW', rows '#143 EVENT REVIEW imp 8 global <user>_mind's GitHub history was rewritten and force-pushe...' and '#132 DECISION REVIEW imp 10 global PRIVACY: git identity for <user>_mind must always be s...'.
      ```

- [ ] **C2. Save correction says what it waits for (corrected D3).** Still in Needs review, open
      any row and press `FIX IT` in its box. Press `SAVE CORRECTION` without changing the text,
      then press `CANCEL`.
      Pass: `SAVE CORRECTION` is lit, not greyed (since 151260f, DASH-D1-062). Pressing it sends
      nothing, shows `REQUIRED: CHANGE THE TEXT` under the box and puts the cursor in it. `CANCEL`
      closes the editor and the entry is unchanged.
      <!-- src: web/src/screens/memoryReview.tsx FixEditor (Save correction enabled unless busy; correctionNeeds, fix-required line, focus) -->
      Fail: a toast `corrected: now #...` (a correction was written: paste it), or no line appears.

      **Evidence:**
      ```
      [agent] PASS: same sandbox: opened #444, its box read 'Is it right? | CORRECT | FIX IT | WRONG'; FIX IT opened the editor; SAVE CORRECTION disabled=false; pressing it on unchanged text sent 0 non-GET requests, showed 'REQUIRED: CHANGE THE TEXT', focus on 'Correction'; CANCEL closed the editor; no write request at any point.
      ```

---

## D. Notes (checklist 13, re-test of A1)

Added 2026-10-19: checklist 13 came back with A1 open. All of A1 passed on 2026-10-18 except its
last words, `a greyed SAVE NOTE`. This step writes nothing: an empty note is never saved.

- [ ] **D1. SAVE NOTE says what it waits for (corrected end of A1).** Click `Notes` in the side
      bar. Leave the composer empty and press `SAVE NOTE`.
      Pass: `SAVE NOTE` is lit, not greyed (since 151260f, DASH-D1-062). Pressing it saves
      nothing, shows `REQUIRED: WRITE THE NOTE` under the composer and puts the cursor in it.
      <!-- src: web/src/notes/NotesScreen.tsx Composer ("Save note", the required line, focus) -->
      Fail: a note appears in the list (paste it and delete it), or no line appears.

      **Evidence:**
      ```
      [agent] PASS: headless Chrome 1440x900 on a fresh sandbox copy of today's data (port 4401): /notes, SAVE NOTE disabled=false; pressed with the composer empty -> 'REQUIRED: WRITE THE NOTE', focus on 'New note', 0 write requests (no note saved).
      ```

---

## E. Issues toolbar (checklist 12, re-test of A2)

Added 2026-10-19: checklist 12 came back with A2 open. The groups opened and closed as they
should on 2026-10-18; the list of groups was out of date (ORIGIN came with cd5124f, DASH-D1-009).

- [ ] **E1. FILTERS opens and closes seven chip groups (corrected A2).** Click `Issues` in the
      side bar, then `FILTERS`. Then click `FILTERS` again.
      Pass:
      - A row of groups opens under the toolbar: `STATUS`, `SEVERITY`, `AREA`, `PROJECT`,
        `ORIGIN` (`+ REPORTED BY YOU`, `+ NO ORIGIN RECORDED`), `HAS SCREENSHOT`, `CIRCLING`.
      - The second click closes them, and the toolbar is one row again.
      <!-- src: web/src/issues/IssuesScreen.tsx (setFiltering toggle, aria-expanded); web/src/issues/model.ts issueFilters -->
      Fail: a group missing, or the groups do not close. Say which.
      > Expected, do not report: `AREA` may hold no chips. Its chips are the areas your issues
      > name, and issues written outside the dashboard have none.

      **Evidence:**
      ```
      [agent] PASS: same sandbox, /review/issues: FILTERS aria-expanded false -> click -> true, groups STATUS, SEVERITY, AREA, PROJECT, ORIGIN ('+ REPORTED BY YOU', '+ NO ORIGIN RECORDED'), HAS SCREENSHOT, CIRCLING all shown; second click -> aria-expanded false. No write requests.
      ```

---

## F. Rounds (checklist 09, re-test of F1)

Added 2026-10-19: checklist 09 came back with F1 open. Its last line expected a `LIVE` badge on
DASH-D1-005's round 02, which was right while checklist 03 was pending; that checklist has been
completed since, so no round of DASH-D1-005 is live. This step only reads.

- [ ] **F1. A Board ticket panel with rounds shows `Rounds (N)` (corrected F1).** Open:
      ```
      http://127.0.0.1:4317/board?ticket=DASH-D1-005
      ```
      Pass:
      - The ticket panel shows a `ROUNDS` section with a button `ROUNDS (2)`.
      - Click it: the address becomes `/rounds?ticket=DASH-D1-005`, and the line reads
        `DASH-D1-005 · 2 ROUNDS`.
      - Neither card (`ROUND 02 · FILE 03`, `ROUND 01 · FILE 01`) has a `LIVE` badge: both
        checklists are completed. `LIVE` marks only a round whose checklist is still pending.
      <!-- src: web/src/screens/BoardScreen.tsx TicketPanel ("Rounds (" + n + ")"); web/src/rounds/RoundsScreen.tsx (the Live badge on a pending round) -->
      Fail: no `ROUNDS` section, another count, or a `LIVE` badge. Paste the cards' first lines.

      **Evidence:**
      ```
      [agent] PASS: headless Chrome 1440x900 on your live dashboard (read only, 0 write requests), 2026-10-19: /board?ticket=DASH-D1-005 showed the button 'ROUNDS (2)'; the click led to '/rounds?ticket=DASH-D1-005', line 'DASH-D1-005 · 2 ROUNDS'; cards 'ROUND 02 · FILE 03 | 2026-10-17 · 76 pass · 2 fail · 0 unmarked' and 'ROUND 01 · FILE 01 | 2026-10-17 · 29 pass · 0 fail · 0 unmarked'; no LIVE badge on the page.
      ```

---

## Known limits

- Accepted limit (DASH-D1-010 F7): spend.py cost_of_ticket runs one extra history query per issue per minute (internal, not visible).
- Accepted limit (DASH-D1-010 F9): at the default limit (80k tokens, 3 rounds) about 3 in 10 of your tickets show 'going in circles'; the limit is changeable per project on the Issues screen; a ticket closed from the command line without Verify counts 0 fix rounds.
- Dictation is only tested in the browser you use; A3's second and third Pass lines are the
  browsers without a working speech service.
- A1 and A2 re-check only the lines that were wrong; the rest of C6 and E20 passed on 2026-10-18.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard's branch and commit |
| `<user>-dashboard` | Builds the web app if needed and starts the dashboard on 127.0.0.1:4317 |
| `grep -c '...' web/src/checklist/StepCard.tsx` | Counts the line that limits the issue chip to failed steps |

Nothing here writes anything. No step spends money.
