# Rounds page, manual tests (DASH-D1-031)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `09-2026-10-17_rounds-manual-tests_reviewed.md`. Ticket DASH-D1-031 closes only on your marks.

This covers the new Rounds page (Workspace > Rounds). The page shows a ticket's manual-test
checklists as rounds, oldest first, and covers these parts:
- the ticket picker with its sort and Project chips;
- the round cards (`ROUND NN · FILE NN`, the bar, the counts, `LIVE`);
- the step-history matrix with its chips, its order and its own sort;
- the round summary and `Carried over`;
- the ticket's own Project chips (`repo=`);
- the links from a Board ticket panel and from a Checklists row;
- Back and reload;
- one negative check: a ticket that a checklist only mentions in passing gets no round.

**What this changes.** Nothing. The Rounds page only reads your checklists, their `_reviewed.md`
twins and the dashboard's saved marks. The only writes are your own marks on this checklist in the
runner (tab 1), which the runner saves as it always does. P3 and H3 check that no checklist file
changed.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). No step needed a change.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099 after 492188f (the shared HTML-comment rule, DASH-D1-046): every step id, title and line of the checklists Rounds reads is unchanged, and SIMP-D2-093's two rounds still parse to 15 and 21 steps. P1 asks for db7a099.
**Covers:** server/rounds.py, server/routes/rounds.py, server/routes/checklists.py, server/routes/tickets.py, web/src/rounds, web/src/screens/BoardScreen.tsx, web/src/screens/sort.tsx, web/src/screens/filters.tsx, web/src/checklist/ChecklistList.tsx
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.
**Corrected:** re-stamped against e7c3eb9, the slice 3 branch fix (DASH-D1-048). The Step history
card now has its own sort, so the new step C5 walks it and B4 names which `Sort` select it means.
A3 and B6 quote the Project chips in lowercase, as they read since 72a74e1 (DASH-D1-045). The two
Minors F4 and F5 are fixed, so Known limits says so, and why F5 is not walked by hand; it also
names Carried over's new sort, which shows only after a failed step.

**How a checklist becomes a round of a ticket** (ruling R-D38 as amended):
- its `# Title` line names the ticket; or
- its "closes only on your marks" sentence names the ticket; or
- the ticket records the checklist's path in its database.

An id anywhere else does not count: a `**Branch under test:**` line, a passing mention, a step.

**One terminal, two tabs.**
- **Tab 1:** keep this checklist open in the runner and mark it there. Section E reads your marks
  from it, so mark in the runner, not in the file by hand.
- **Tab 2:** do the Rounds, Board and Checklists steps in a second browser tab.
- **The terminal:** the commands only read files; run them in any terminal.

## Prerequisites

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped, per the agent brief): git -C $DS branch --show-current -> develop; git log -1 --format=%h -> f572335. 3e00210, db7a099 and e7c3eb9 are all ancestors of f572335 (git merge-base --is-ancestor).
      ```
- [x] **P2. The dashboard is restarted, so its server and pages are the same version.** In the
      terminal where `<user>-dashboard` runs, press Ctrl-C, then start it again:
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
      [agent] For you: the sandbox starts the server with python -m server on port 4406 (log: <user>_dashboard: http://127.0.0.1:4406/#token=...), not through bin/<user>-dashboard, so the launcher's own lines were not seen. They exist in bin/<user>-dashboard (say "building the web app" line 58, say "running on $BASE, press Ctrl-C to stop" line 77). web/dist was newer than every file under web/src.
      ```
- [x] **P3. A fingerprint of the testing trees before you start.** It leaves out this checklist
      itself, in case you mark it by hand. In any terminal:
      ```
      for d in ~/projects/<user>_mind/testing ~/projects/<user>_dashboard/testing; do find "$d" -type f -name '*.md' ! -name '09-2026-10-17_rounds-manual-tests*' -exec md5sum {} + ; done | sort | md5sum
      ```
      Pass: one line, a 32-character hex value and a `-`. Write the value in this step's Evidence box
      Fail: an error. Paste it.
      > H3 runs the same command at the end; the value must be the same.

      **Seen:**
      ```
      [agent] PASS: run on the sandbox's two testing trees ($BR/testing and $DS/testing, sandbox prefix stripped from the paths): 2b8209fa663658056fe257669cb28939  -
      ```

---

## A. The picker

- [x] **A1. Rounds is in the SideNav, and the picker lists tickets by most rounds.** In tab 2,
      click `Rounds` under `WORKSPACE` in the left SideNav (it sits right under `Board`).
      Pass:
      - The top bar reads `READY. LOAD "ROUNDS",8,1`.
      - The middle column starts `TICKETS · <a number>`, with a `Most rounds` select and a
        down arrow.
      - Each row is a ticket id with a faint line `<project> · <N> rounds · <date>`.
      - The rows run from the most rounds down. On 2026-10-17 the first was `SIMP-D2-099` with
        `<user>_mind · 3 rounds · 2026-09-06`.
      - The right side shows the dashed card `PICK A TICKET TO SEE ITS ROUNDS`.
      <!-- src: web/src/shell/Shell.tsx navSections ("/rounds", "Rounds"); web/src/rounds/RoundsScreen.tsx Picker ("Tickets · ", plural(t.rounds, "round")), RoundsScreen DashedNote "Pick a ticket to see its rounds"; model.ts PICKER_SORTS (rounds: defaultDir desc) -->
      Fail: no `Rounds` item, or the rows are not ordered by their round count. Paste the first
      three rows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: clicked Rounds in the SideNav (under Board). Top bar READY. LOAD "ROUNDS",8,1. Middle column TICKETS · 134, select Most rounds, arrow button data-dir=desc. First rows: SIMP-D2-099 | <user>_mind · 3 rounds · 2026-09-06; DASH-D1-005 | <user>_dashboard · 2 rounds · 2026-10-17; SIMP-D2-126 | <user>_mind · 2 rounds · 2026-09-27. All 134 rows ordered by round count descending (checked in the page). Right side: PICK A TICKET TO SEE ITS ROUNDS.
      ```
- [x] **A2. Sort by newest round, then flip the direction.** Pick `Newest round` in the select.
      Then click the arrow beside it.
      Pass:
      - After the select, the address bar holds `picker.sort=newest`, and the rows run from the
        newest date down (on 2026-10-17 the top rows were `DASH-…` tickets dated `2026-10-17`).
      - After the arrow, it also holds `picker.dir=asc`, and the dates run from the oldest up.
      <!-- src: web/src/rounds/model.ts PICKER_SORTS, PICKER_PREFIX "picker."; web/src/screens/sort.tsx SortControls (compact: the arrow alone) -->
      Fail: the order does not change, or the address bar does not change. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: after Newest round the URL is /rounds?picker.sort=newest, top rows DASH-D1-009/014/018/021 dated 2026-10-18 (today's copy, newer than the checklist's 2026-10-17), dates descending over all rows. After the arrow: /rounds?picker.sort=newest&picker.dir=asc, top rows CIV-D1-002/004/008 dated 2026-07-16, dates ascending over all rows.
      ```
- [x] **A3. The Project chips.** Under the select, click `+ <user>_dashboard · <a number>` (the
      project names keep their own case; the label `PROJECT` is in capitals).
      Pass:
      - The address bar holds `picker.project=<user>_dashboard`.
      - Every row starts `DASH-`.
      - The chip becomes a filled tag `<user>_dashboard · <the number>` with an `×`.
      Then click the `×` to clear it.
      <!-- src: web/src/rounds/model.ts pickerFilters (key picker.project, projectValues); web/src/screens/filters.tsx projectValues (ownCase), FilterRow -->
      Fail: rows of another project stay, or nothing changes. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: chip read + <user>_dashboard · 48 under the label PROJECT. After the click: URL holds picker.project=<user>_dashboard, all 48 rows start DASH-, the chip became the tag <user>_dashboard · 48 with × (Remove Project <user>_dashboard). After ×: URL back to /rounds?picker.sort=newest&picker.dir=asc and all rows listed.
      ```

## B. One ticket's rounds: SIMP-D2-093 has exactly 2 here

- [x] **B1. Count SIMP-D2-093's own checklists from the files first.** In the terminal:
      ```
      grep -lE "^# .*SIMP-D2-093|Ticket SIMP-D2-093 closes only on your" ~/projects/<user>_mind/testing/*/*-manual-tests.md ~/projects/<user>_mind/testing/*/completed/*-manual-tests.md 2>/dev/null | wc -l; grep -l "Branch under test:\*\* feature/SIMP-D2-093" ~/projects/<user>_mind/testing/*/completed/*-manual-tests.md | wc -l
      ```
      Pass: `2`, then `6`.
      - Two checklists name SIMP-D2-093 in their title: 07 and 10 of 2026-09-06.
      - Six carry it in the branch name of their `Branch under test` line. That line never counts.
      Fail: other numbers. Paste them; the Pass lines below then do not hold as written.

      **Seen:**
      ```
      [agent] PASS: run on the sandbox brain's copy of <user>_mind/testing ($BR/testing): first grep | wc -l -> 2; second -> 6.
      ```
- [x] **B2. Open SIMP-D2-093.** In the picker set the select back to `Most rounds`, then click the
      row `SIMP-D2-093` (it is near the top: it has 2 rounds).
      Pass:
      - The address bar is `/rounds?…ticket=SIMP-D2-093` (the picker's keys stay).
      - The top bar reads `READY. LOAD "ROUNDS/SIMP-D2-093",8,1`.
      - The small line above the big title reads `SIMP-D2-093 · 2 ROUNDS`.
      - The picker row has a green bar on its left.
      <!-- src: web/src/rounds/RoundsScreen.tsx pick() (setQuery ticket, push), rounds-head (label + " · " + plural(rounds.length, "round")), Picker aria-current border -->
      Fail: any other count. Paste the line.
      > Expected, do not report: the big title reads
      > `MEMORY SUPERSEDE / RETIRE / AUTHORED_AT — RE-RUN OF THE UNEXECUTED ROUND-07 STEPS (SIMP-D2-093)`,
      > the newest round's checklist title, not a ticket title. SIMP-D2-093 was made on machine D2,
      > so this machine's tickets database does not have it. The page then falls back to the
      > checklist's title.
      > <!-- src: web/src/rounds/RoundsScreen.tsx title (detail.data?.title ?? newest?.note) -->

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: set Most rounds, clicked SIMP-D2-093. URL /rounds?picker.sort=rounds&ticket=SIMP-D2-093. Top bar READY. LOAD "ROUNDS/SIMP-D2-093",8,1. Line SIMP-D2-093 · 2 ROUNDS. Picker row aria-current with a 3px left border rgb(148, 224, 137). Title MEMORY SUPERSEDE / RETIRE / AUTHORED_AT — RE-RUN OF THE UNEXECUTED ROUND-07 STEPS (SIMP-D2-093), as the callout expects.
      ```
- [x] **B3. The cards: place, file number, bar and counts, newest first.**
      Pass, two cards in this order:
      - `ROUND 02 · FILE 10`: a full green bar and `2026-09-06 · 15 pass · 0 fail · 0 unmarked`.
        It has the green border, because it is the round selected when the address names none.
      - `ROUND 01 · FILE 07`: a bar about half green and
        `2026-09-06 · 11 pass · 0 fail · 10 unmarked`.
      - Neither has a `LIVE` badge: both are completed checklists, read from their
        `_reviewed.md` twins.
      <!-- src: web/src/rounds/RoundsScreen.tsx RoundCard ("ROUND " + n, " · FILE " + file.number, round-counts); model.ts defaultRound (Live, else the newest); server/routes/rounds.py _round (completed: twin_results) -->
      Fail: other counts, or the file number missing. Paste both cards' lines.
      > Expected, do not report: `ROUND 01` is its place among this ticket's rounds, oldest first.
      > `FILE 07` is the file's own `07-` prefix, the day's sequence number that the Checklists list
      > shows as `Round 07`.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: card 1 ROUND 02 · FILE 10 | 2026-09-06 · 15 pass · 0 fail · 0 unmarked, bar 100% green, aria-pressed=true, border rgb(148, 224, 137). Card 2 ROUND 01 · FILE 07 | 2026-09-06 · 11 pass · 0 fail · 10 unmarked, bar 52% green. No LIVE badge on either. Screenshot .work/DASH-D1-068/evidence/09-2026-10-17_rounds-manual-tests/B3.png
      ```
- [x] **B4. The order toggle and the sort.** Above the cards, click the `NEWEST FIRST` button.
      Then pick `Round` in the `Sort` select above the cards (the `STEP HISTORY` card below has a
      `Sort` select of its own; C5 walks it).
      Pass:
      - After the button, it reads `OLDEST FIRST`, the address bar holds `dir=asc`, and `ROUND 01`
        comes first. The step-history columns below read `01  02`.
      - After the select, the address bar holds `sort=round` and no `dir`. The button reads
        `HIGHEST FIRST`, and `ROUND 02` is first again.
      <!-- src: web/src/rounds/model.ts ROUND_SORTS (date: Oldest first / Newest first, round: Lowest first / Highest first, both desc by default); RoundsScreen StepHistory (columns follow the shown rounds) -->
      Fail: the cards or the columns do not move. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: button NEWEST FIRST -> OLDEST FIRST, URL ...&dir=asc, ROUND 01 · FILE 07 first, step-history columns STEP / 01 / 02. Then Sort = Round: URL ...&sort=round with no dir, button HIGHEST FIRST, ROUND 02 · FILE 10 first.
      ```
- [x] **B5. The Result chips.** Beside the sort, click `+ ALL PASSED · 1`.
      Pass:
      - The address bar holds `result=passed`.
      - Only the `ROUND 02 · FILE 10` card is left, and the step history has one round column, `02`.
      - Next to it, `HAS FAILURES · 0`.
      Then click the `×` on the tag to clear it.
      <!-- src: web/src/rounds/model.ts roundFilters (result: failures | passed), roundViews outcome -->
      Fail: both cards stay. Paste the chip row.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: chip row RESULT + HAS FAILURES · 0 + ALL PASSED · 1. After the click: URL ...&result=passed, only ROUND 02 · FILE 10 left, step history columns STEP / 02, HAS FAILURES · 0 beside it. × cleared it: both cards back, result gone from the URL.
      ```
- [x] **B6. The ticket's own Project chips.** In the same row, click `+ <user>_mind · 2` under
      `PROJECT` (in lowercase, as the project is registered).
      Pass:
      - The address bar holds `repo=<user>_mind`; both cards stay.
      - The picker's own chips are not set: no `picker.project` appears in the address bar.
      Then click the `×` to clear it.
      <!-- src: web/src/rounds/model.ts roundFilters (key "repo", the project whose testing tree holds the file, projectValues) -->
      Fail: `picker.project` changes, or cards vanish. Paste the address bar.
      > Expected, do not report: SIMP-D2-093's rounds are all in <user>_mind, so this chip hides
      > nothing here. No ticket on this machine has rounds in two repos (Known limits).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: clicked + <user>_mind · 2 under PROJECT in the rounds row. URL /rounds?picker.sort=rounds&ticket=SIMP-D2-093&sort=round&repo=<user>_mind, both cards stay, no picker.project in the URL. × cleared it.
      ```

## C. The step history

- [x] **C1. Rows match by id AND title, so a renumbered step is its own row.** Look at the
      `STEP HISTORY` card. Its columns are `01` and `02`; flip the order button if needed.
      Pass:
      - The first row is `PRE1 Git Bash in ~/projects/simplex_mind with the venv active …` with a
        green square in both columns.
      - The row `B1 Retire the successor with a reason.` has a dashed square in `01` (not marked)
        and a green square in `02`.
      - There are two rows with `A2`:
        - `A2 The chain is visible from the new entry.` has a `·` in `01` and green in `02`;
        - `A2 Write the entry that will be superseded.` has green in `01` and a `·` in `02`.
      - Round 01's own `A4 The chain is visible from the new entry.` is a separate row.
      - The column of the selected round is tinted.
      <!-- src: web/src/rounds/model.ts stepKey (id + title), stepRows, cellOf ("absent" when the round has no such step); RoundsScreen StepHistory (absent: "·", unmarked: dashed square) -->
      Fail: one row per id with both rounds' squares in it. That would move a result to another
      step. Paste the A2 rows.
      > Expected, do not report: two rows labelled `A2` (and two `A1`, `C1`, `D1`, `PRE3`). Round 10
      > renumbered round 07's steps: its `A2` is round 07's `A4`. A result is never moved onto a
      > step with another title (ruling R-D10).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406 (dir=asc, columns 01 02), 31 rows. First row PRE1 Git Bash in ~/projects/simplex_mind with the venv active ... [01 pass, 02 pass]. B1 Retire the successor with a reason. [01 not marked (dashed), 02 pass]. Two A2 rows: The chain is visible from the new entry. [01 ·, 02 pass]; Write the entry that will be superseded. [01 pass, 02 ·]. A4 The chain is visible from the new entry. [01 not marked, 02 ·] is its own row. Duplicate ids A1, A2, C1, D1, PRE3: 2 rows each. The selected round's column (02) cells have a tinted background rgba(108, 94, 181, 0.14), the others none.
      ```
- [x] **C2. The chips: only failing now, changed between rounds.** Above the rows, click
      `+ ONLY FAILING NOW · 0`.
      Pass:
      - The address bar holds `failing=yes`.
      - The rows are replaced by `NO STEP MATCHES`.
      - `+ CHANGED BETWEEN ROUNDS · 0` sits beside it.
      Clear the tag with its `×`; all rows come back.
      <!-- src: web/src/rounds/model.ts STEP_FILTERS (failing, changed); RoundsScreen StepHistory ("No step matches") -->
      Fail: rows stay listed. Paste the chip row.
      > Expected, do not report: both counts are 0. No checklist on this machine has a failed step
      > in its twin or in saved marks, so nothing fails now and nothing changed between pass and
      > fail.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: after + ONLY FAILING NOW · 0 the URL holds failing=yes, the step history reads NO STEP MATCHES, and + CHANGED BETWEEN ROUNDS · 0 sits beside the tag Only failing now · 0 ×. × brought all 31 rows back.
      ```
- [x] **C3. A square opens its step in the runner.** Click the green square of row `B1` in
      column `02`.
      Pass: the runner opens `10-2026-09-06_memory-supersede-retire-rerun-manual-tests.md` and
      scrolls to step `B1`. The top bar reads
      `READY. LOAD "CHECKLISTS/SIMPLEX_MIND/10-2026-09-06_MEMORY-SUPERSEDE-RETIRE-RERUN-MANUAL-TESTS.MD",8,1`,
      cut short with `…` when the window is narrow.
      <!-- src: web/src/rounds/model.ts roundLink (runner path + ?step=); web/src/checklist/ChecklistRunner.tsx crumbs ["<user>_mind", "Checklists", project, name], STEP_KEY scroll -->
      Fail: nothing opens, or another file. Paste the address bar.
      > Expected, do not report: the address bar briefly holds `?step=B1`, which the runner then
      > removes once it has scrolled.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: clicked the 02 square of B1 (Round 02 B1 pass). URL /checklists/<user>_mind/2026-09-06/10-2026-09-06_memory-supersede-retire-rerun-manual-tests.md?step=B1, then the ?step=B1 was dropped. Top bar READY. LOAD "CHECKLISTS/SIMPLEX_MIND/10-2026-09-06_MEMORY-SUPERSEDE-RETIRE-RERUN-MANUAL-TESTS.MD",8,1. The page scrolled: the B1 card sits at y=195 and PRE1 at y=-1981.
      ```
- [x] **C4. Back returns to the rounds as you left them.** Press the browser's Back button.
      Pass: the Rounds page for SIMP-D2-093 is back with the same sort, order and chips in the
      address bar as before C3.
      <!-- src: web/src/router.tsx navigate (push), memory #381 state in the URL -->
      Fail: the picker without a ticket, or the sort or chips are lost. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: browser Back returned /rounds?ticket=SIMP-D2-093&dir=asc, identical to the URL before C3.
      ```
- [x] **C5. The step history's own sort, in the address.** In the `STEP HISTORY` card, the `Sort`
      select reads `Step order` and the button beside it `CHECKLIST ORDER`. Pick `Latest result` in
      that select. Then click the button beside it. Then press F5.
      Pass:
      - Before: the first row is `PRE1 Git Bash in ~/projects/simplex_mind …` (as in C1).
      - After `Latest result`: the address bar holds `steps.sort=result` and no `steps.dir`, and
        the button reads `FAILING FIRST`. The first rows are the steps no round marked, in their
        checklist order: `A3 Supersede it.`, `A4 The chain is visible from the new entry.`,
        `A5 …and from the old entry, which is now closed.`, each with a dashed square in `01` and a
        `·` in `02`. The rows with green squares follow, `PRE1` first among them.
      - After the button: the address bar also holds `steps.dir=desc`, the button reads
        `PASSING FIRST`, `PRE1` is the first row again, and the rows with a dashed square are at the
        bottom.
      - After F5: the address bar and the order are unchanged.
      - The rounds' own `sort` and `dir`, and the round cards, did not change.
      Then pick `Step order` again in the Step history's `Sort` select.
      <!-- src: web/src/rounds/model.ts STEP_SORTS (order "Step order", asc "Checklist order"; result "Latest result", asc "Failing first", desc "Passing first", LATEST_RANK fail 0, none 1, pass 2, ties keep step order), STEPS_PREFIX "steps.", stepRows (latest: the last marked cell, null when none); web/src/rounds/RoundsScreen.tsx StepHistory (SortControls prefix steps., name "steps"); web/src/screens/sort.tsx SortControls (a new sort drops its dir), DirButton -->
      Fail: the rows keep their C1 order after `Latest result`, the address keys lack `steps.`, or
      the round cards re-sort. Paste the address bar and the first three rows.
      > Expected, do not report: nothing is listed as failing first. No step failed in either
      > round, so the steps no round marked come first and the passing ones after them.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: before: Sort steps = Step order, button CHECKLIST ORDER, first row PRE1. After Latest result: URL ...&steps.sort=result (no steps.dir), button FAILING FIRST, first rows A3 Supersede it., A4 The chain is visible from the new entry., A5 ...and from the old entry, which is now closed. (each 01 not marked, 02 ·), first green row PRE1. After the button: ...&steps.sort=result&steps.dir=desc, PASSING FIRST, PRE1 first, last rows A8, C3, E1 with dashed squares. After reload: URL and row order identical. Round cards ROUND 01 · FILE 07;ROUND 02 · FILE 10 unchanged and the rounds' sort/dir keys unchanged. Set back to Step order.
      ```

## D. The summary and Carried over

- [x] **D1. The selected round's summary.** Scroll below the step history; `ROUND 02` is selected.
      Pass:
      - A card `ROUND 02` with the text
        `Memory supersede / retire / authored_at — re-run of the unexecuted round-07 steps (SIMP-D2-093)`.
      - `PASS 15` and `FAIL 0`, and the buttons `OPEN ROUND` and
        `ALL ROUNDS OF MEMORY-SUPERSEDE-RETIRE-RERUN`.
      - At its foot, `10-2026-09-06_MEMORY-SUPERSEDE-RETIRE-RERUN-MANUAL-TESTS.MD` and `2026-09-06`.
      - Beside it, a card `CARRIED OVER FROM ROUND 01` reading `Nothing failed in the previous round.`
      <!-- src: web/src/rounds/RoundsScreen.tsx Summary (Card label "Round " + n, titleBlock file name and date, StatReadout Pass/Fail), Carried ("Carried over from round " + prev.n, "Nothing failed in the previous round.") -->
      Fail: another round's file, or no Carried over card. Paste both cards.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: summary ROUND 02 | Memory supersede / retire / authored_at — re-run of the unexecuted round-07 steps (SIMP-D2-093) | PASS 15 | FAIL 0 | OPEN ROUND | ALL ROUNDS OF MEMORY-SUPERSEDE-RETIRE-RERUN | 10-2026-09-06_MEMORY-SUPERSEDE-RETIRE-RERUN-MANUAL-TESTS.MD | 2026-09-06. Beside it CARRIED OVER FROM ROUND 01 | Nothing failed in the previous round.
      ```
- [x] **D2. Select round 01.** Click the `ROUND 01 · FILE 07` card.
      Pass:
      - The address bar holds `round=01` and that card has the green border.
      - The summary reads `ROUND 01` with `PASS 11` and `FAIL 0`.
      - The other card reads `CARRIED OVER` and `No earlier round.`
      - In the step history the `01` column is now tinted.
      <!-- src: web/src/rounds/RoundsScreen.tsx RoundCard onClick setQuery({ round }), Carried ("No earlier round.") -->
      Fail: the summary does not change. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: clicked ROUND 01 · FILE 07: URL ...&round=01, that card aria-pressed=true with border rgb(148, 224, 137). Summary ROUND 01 ... PASS 11 FAIL 0 ... 07-2026-09-06_MEMORY-SUPERSEDE-RETIRE-MANUAL-TESTS.MD. Other card CARRIED OVER | No earlier round. The 01 column (last of STEP,02,01) is the tinted one. Screenshot .work/DASH-D1-068/evidence/09-2026-10-17_rounds-manual-tests/D2.png
      ```
- [x] **D3. Open a round in the runner.** Press `OPEN ROUND` in the summary.
      Pass: the runner opens `07-2026-09-06_memory-supersede-retire-manual-tests.md`, read only (a
      completed checklist), with its returned marks shown. Press the browser's Back button; the
      Rounds page comes back with `round=01`.
      <!-- src: web/src/rounds/RoundsScreen.tsx Summary "Open round" (roundLink) -->
      Fail: nothing opens, or Back loses `round=01`. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: OPEN ROUND opened /checklists/<user>_mind/2026-09-06/07-2026-09-06_memory-supersede-retire-manual-tests.md, toolbar 11 OF 21 MARKED | DONE · READ ONLY | PREVIEW REVIEWED.MD, PASSED · 11, UNMARKED · 10. Back returned /rounds?ticket=SIMP-D2-093&round=01.
      ```

## E. Live: this checklist's own round, read from your marks in tab 1

- [x] **E1. This checklist is DASH-D1-031's Live round.** Mark the steps above in tab 1 first. Then,
      in tab 2, open:
      ```
      http://127.0.0.1:4317/rounds?ticket=DASH-D1-031
      ```
      Pass:
      - `DASH-D1-031 · 1 ROUND`, and one card `ROUND 01 · FILE 09` with a `LIVE` badge.
      - The card reads `2026-10-17 · <p> pass · <f> fail · <u> unmarked`, where `<p>` is the number
        of boxes you have marked passed in tab 1 so far, and `<f>` the number marked failed.
      - Write `<p>` in this step's Evidence box
      <!-- src: server/routes/rounds.py list_rounds (live: the newest pending round), _round (pending: marks_results from data/marks/); web/src/rounds/RoundsScreen.tsx RoundCard (Badge "Live") -->
      Fail: no `LIVE` badge, or `0 pass` although you have marked steps passed. Paste the card.
      > Skipped if you mark this file by hand instead of in the runner: then there are no saved
      > marks to read, and the card shows `0 pass`. Write "skipped, marked by hand" and go to F.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, two tabs in one browser: before any marks /rounds?ticket=DASH-D1-031 read DASH-D1-031 · 1 ROUND and ROUND 01 · FILE 09 | LIVE | 2026-10-17 · 0 pass · 0 fail · 30 unmarked. After marking P1, A1, A2, A3 passed in the sandbox runner (tab 1) and reloading tab 2: 4 pass · 0 fail · 26 unmarked. p = 4 (sandbox marks only; your own run gives your own number).
      ```
- [x] **E2. The Live card follows your marks.** In tab 1 mark E1 passed (if it passed). Back in
      tab 2, wait about 5 seconds; the page polls.
      Pass: the card's pass count is one more than the `<p>` you wrote in E1. The page reloaded
      nothing; the count changed by itself.
      <!-- src: web/src/rounds/RoundsScreen.tsx usePoll("/api/rounds…", 5000) -->
      Fail: the count stays. Paste the card's line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: marked E1 passed in tab 1, waited 7 s on tab 2 with no navigation (0 framenavigated events): card ROUND 01 · FILE 09 | LIVE | 2026-10-17 · 5 pass · 0 fail · 25 unmarked, one more than E1's 4.
      ```

## F. The links from the Board and the Checklists list

- [ ] **F1. A Board ticket panel with rounds shows `Rounds (N)`.** In tab 2 open:
      ```
      http://127.0.0.1:4317/board?ticket=DASH-D1-005
      ```
      Pass:
      - The ticket panel shows a `ROUNDS` section with a button `ROUNDS (2)`. On 2026-10-17
        DASH-D1-005 had two rounds: `01-2026-10-17_dashboard-v1` names it in its title, and
        `03-2026-10-17_navigation-sort-filter` is the checklist the ticket records.
      - Click the button: the address bar becomes `/rounds?ticket=DASH-D1-005`, and the line
        reads `DASH-D1-005 · 2 ROUNDS`.
      - Card `ROUND 02 · FILE 03` has the `LIVE` badge: it is the newest pending one.
      <!-- src: web/src/screens/BoardScreen.tsx TicketPanel (useGet /api/rounds?ticket=, Section "Rounds", "Rounds (" + n + ")"), web/src/rounds/model.ts roundsPath -->
      Fail: no `ROUNDS` section, or another count. Paste the panel's sections.

      **Seen:**
      ```
      [agent] FAIL (CHECKLIST STALE): headless Chrome 1440x900, sandbox port 4406: /board?ticket=DASH-D1-005 shows ROUNDS with button ROUNDS (2); the click leads to /rounds?ticket=DASH-D1-005 and DASH-D1-005 · 2 ROUNDS (both pass). But ROUND 02 · FILE 03 has no LIVE badge: it reads ROUND 02 · FILE 03 | 2026-10-17 · 76 pass · 2 fail · 0 unmarked. Checklist 03-2026-10-17_navigation-sort-filter has been completed since (it is in testing/2026-10-17/completed/ with its _reviewed.md twin, in the live tree too), so no round of DASH-D1-005 is pending and no LIVE is the correct behaviour. The step's LIVE line no longer holds.
      ```
- [x] **F2. A ticket with no rounds has no Rounds section.** Open:
      ```
      http://127.0.0.1:4317/board?ticket=DASH-D1-003
      ```
      Pass: the panel shows DASH-D1-003 (P2 read API), with `FINDINGS` and `NOTES` sections and no
      `ROUNDS` section. No checklist names or records it.
      <!-- src: web/src/screens/BoardScreen.tsx TicketPanel (rounds > 0) -->
      Fail: a `ROUNDS` section. Paste its button.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: /board?ticket=DASH-D1-003 shows DASH-D1-003 with its P2 read API title, FINDINGS and NOTES sections, no ROUNDS section and no Rounds ( button (the only Rounds lines on the page are the SideNav item and other tickets' titles).
      ```
- [x] **F3. A Checklists row links only the tickets the checklist names as its own.** Open:
      ```
      http://127.0.0.1:4317/checklists?ticket=DASH-D1-031
      ```
      Pass:
      - One row, `rounds`, dated `2026-10-17`. Its faint ticket line lists `DASH-D1-031` and the
        other ids this file mentions: SIMP-D2-093, SIMP-D2-096, SIMP-D2-099, DASH-D1-005 and
        others.
      - On its right there is exactly one button, `ROUNDS · DASH-D1-031`.
      - Click it: the address bar becomes `/rounds?ticket=DASH-D1-031`.
      <!-- src: web/src/checklist/ChecklistList.tsx ChecklistRow (round_ticket_ids → "Rounds · " + id); server/routes/checklists.py round_ids -->
      Fail: a `ROUNDS ·` button for SIMP-D2-093 or any other id this file only mentions. Paste the
      buttons.
      > Expected, do not report: the ticket line and the buttons differ on purpose. The ticket line
      > is every id the file cites; the buttons are only the ids from its title, its
      > closes-only-on-your-marks sentence, or a ticket that records it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: /checklists?ticket=DASH-D1-031 shows one row: 2026-10-17 | ROUND 09 | rounds | DASH-D1-031 · DASH-D1-054 · DASH-D1-056 · DASH-D1-057 · DASH-D1-004 · DASH-D1-046 · SIMP-D2-093 · DASH-D1-048 · DASH-D1-045 · SIMP-D2-099 · DASH-D1-005 · DASH-D1-003 · SIMP-D2-096. Exactly one rounds button: ROUNDS · DASH-D1-031. Its click went to /rounds?ticket=DASH-D1-031.
      ```

## G. Back and reload keep the view

- [x] **G1. A reload keeps the rounds view.** Open:
      ```
      http://127.0.0.1:4317/rounds?ticket=SIMP-D2-093&dir=asc&result=passed&round=02
      ```
      Then press F5.
      Pass: after the reload, still only `ROUND 02 · FILE 10` (the `ALL PASSED` tag set). The
      button reads `OLDEST FIRST`, the summary shows `ROUND 02`, and the address bar is unchanged.
      <!-- src: web/src/rounds/RoundsScreen.tsx (every view key read from useSearchParams) -->
      Fail: the chip, order or selected round is lost. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: opened /rounds?ticket=SIMP-D2-093&dir=asc&result=passed&round=02 and reloaded: URL unchanged, only ROUND 02 · FILE 10, button OLDEST FIRST, summary ROUND 02, tag All passed · 1 ×.
      ```
- [x] **G2. The top bar's Back goes to the picker, keeping its sort.** Open:
      ```
      http://127.0.0.1:4317/rounds?picker.sort=newest&ticket=SIMP-D2-093&round=01
      ```
      Then press the `←` Back button at the left of the top bar.
      Pass: the address bar becomes `/rounds?picker.sort=newest`: `ticket` and `round` are gone,
      and the picker is still sorted by newest round. The right side shows
      `PICK A TICKET TO SEE ITS ROUNDS`.
      <!-- src: web/src/shell/back.tsx parentOf ("/rounds": drops ticket, project, slug, round) -->
      Fail: no `←` button, or the address keeps `ticket=`. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: opened /rounds?picker.sort=newest&ticket=SIMP-D2-093&round=01, clicked the top bar's Back button: URL /rounds?picker.sort=newest, picker select still Newest round, right side PICK A TICKET TO SEE ITS ROUNDS.
      ```

## H. Negative: a passing mention is not a round, and nothing was written

- [x] **H1. SIMP-D2-096 is mentioned in four checklists.** In the terminal:
      ```
      grep -l "SIMP-D2-096" ~/projects/<user>_mind/testing/2026-09-06/completed/*-manual-tests.md | wc -l
      ```
      Pass: `4`. Each mentions it in passing, for example 08's intro: "not survive a paste
      (SIMP-D2-096)".
      Fail: `0`. Paste the output; H2 then proves nothing.

      **Seen:**
      ```
      [agent] PASS: run on the sandbox's $BR/testing/2026-09-06/completed: grep -l SIMP-D2-096 ... | wc -l -> 4. 08's file contains "not survive a paste (SIMP-D2-096)".
      ```
- [x] **H2. It has no rounds.** Open:
      ```
      http://127.0.0.1:4317/rounds?ticket=SIMP-D2-096
      ```
      Pass: the dashed card `NO ROUNDS FOR SIMP-D2-096`. The picker has no `SIMP-D2-096` row (sort
      it by `Newest round` and look among the `2026-09-06` rows).
      <!-- src: web/src/rounds/RoundsScreen.tsx DashedNote "No rounds for " + label; server/rounds.py named_ids -->
      Fail: any round card. Paste the cards' lines.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: /rounds?ticket=SIMP-D2-096 shows NO ROUNDS FOR SIMP-D2-096 and 0 round cards. With Newest round, the picker's 2026-09-06 rows (SIMP-D2-099, 093, 095, 058, 080, ...) include no SIMP-D2-096.
      ```
- [x] **H3. No checklist file changed.** Run P3's command again:
      ```
      for d in ~/projects/<user>_mind/testing ~/projects/<user>_dashboard/testing; do find "$d" -type f -name '*.md' ! -name '09-2026-10-17_rounds-manual-tests*' -exec md5sum {} + ; done | sort | md5sum
      ```
      Pass: the same value you wrote in P3.
      Fail: another value. Run `git -C ~/projects/<user>_mind status --short testing` and
      `git -C ~/projects/<user>_dashboard status --short testing`, and paste both.
      A checklist that a Claude session wrote or edited between P3 and H3 also changes the
      value; the status lines show which file it was.
      > Expected, do not report: your marks on this checklist are saved under the dashboard's
      > `data/marks/`, not beside the checklist, and this file and its `_reviewed.md` twin are left
      > out of the fingerprint, so neither marking nor `SEND BACK` changes this value.

      **Seen:**
      ```
      [agent] PASS: P3's command on the same sandbox trees after all steps: 2b8209fa663658056fe257669cb28939  - (same as P3). git status --short testing is empty in both sandbox repos.
      ```

When everything is marked, press `SEND BACK` in tab 1.

---

## Known limits

- Accepted limit (DASH-D1-031 F6): Four older checklists (the Florida property tax website, two
  backlog sweeps of 2026-09-05, one hand-made decline) name their ticket nowhere the Rounds page
  reads, so they show under no ticket. In detail, 4 of 83 real checklists that cite a ticket:
  - the Florida property tax website-v1 checklist, whose ids are a range;
  - two backlog sweeps of 2026-09-05, which cite their ids only in steps;
  - the hand-made 2026-09-27 decline checklist, which says "closes as won't-fix only on your mark".
- `Carried over`'s chips (Now passes, Still fails, Not re-run) and its sort (`Step order`,
  `Title`, `Now`, `Failures`, kept in the address as `carried.sort=` and `carried.dir=`) only
  appear when a step failed in the previous round. No twin and no saved marks on this machine
  hold a failed step, so they are not walked here. Tests cover them
  (`web/src/rounds/rounds.test.tsx`). The same holds for non-zero counts on `ONLY FAILING NOW` and
  `CHANGED BETWEEN ROUNDS` (C2).
- The step history's `Title` and `Failures` sorts are not walked (C5 walks `Latest result`). With
  no failed step, `Failures` keeps the checklist order; `Title` follows the browser's own
  alphabetical order. Tests cover both.
- The ticket's Project chips (`repo=`) only filter when a ticket has rounds in two repos. None
  does on this machine, so B6 shows the chip and its address key only.
- A round's results land on its steps by step id, as the runner shows them. A completed checklist
  edited after its twin came back could show a result on a renumbered step. The runner does the
  same; no real twin on this machine shows it.
- Two Minors are fixed in the slice 3 branch fix (DASH-D1-048) and are not walked by hand:
  - F4: the Checklists list and Rounds now read a project's tickets database again only when it
    (or its `-wal` file) changed, and at least every 60 seconds. In a rare case (a write that
    leaves the `-wal` file the same size within the same clock tick) a newly recorded checklist
    path shows up only after those 60 seconds.
  - F5: one unreadable tickets.db now leaves only its own project without recorded checklist
    paths; both pages still answer for every other project. Seeing it by hand would need a second
    dashboard on a copy of the brain with a broken tickets.db, and a second server shares this
    one's `data/` folder and starts its own screenshot watcher, which writes captures there. So it
    rests on its automated test (`server/tests/test_rounds.py`).
- The `Open current round` button in the top bar is not walked separately. It opens the `LIVE`
  round, else the newest, the same as `OPEN ROUND` on that round.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the dashboard's branch and commit; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |
| `for d in …; do find "$d" -type f -name '*.md' ! -name '09-2026-10-17_rounds-manual-tests*' -exec md5sum {} + ; done \| sort \| md5sum` | P3, H3: one fingerprint of every checklist file in both testing trees but this one; read only |
| `grep -lE "^# .*SIMP-D2-093\|…" … \| wc -l`, `grep -l "Branch under test:\*\* feature/SIMP-D2-093" … \| wc -l` | B1: counts the checklists that name SIMP-D2-093 as their own, and those that only carry it in a branch name; read only |
| `grep -l "SIMP-D2-096" … \| wc -l` | H1: counts the checklists that mention SIMP-D2-096; read only |
| `git -C … status --short testing` | H3 (on failure only): shows changed files in a testing tree; read only |

No step spends money and nothing is pushed. The only writes are your marks on this checklist in the
runner, saved under the dashboard's `data/marks/`.
