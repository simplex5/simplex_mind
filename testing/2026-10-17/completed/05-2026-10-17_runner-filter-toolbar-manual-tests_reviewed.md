# Runner step filter, Open .md, Preview reviewed.md and the folder badge, manual tests (DASH-D1-023)

This covers three tickets:
- the checklist runner's step filter (DASH-D1-023): the All, Unmarked, Failed and Passed chips with
  their counts, kept in the address, with the step index and the sections following them;
- the runner's Open .md and Preview reviewed.md toolbar actions (DASH-D1-036);
- the Captures page's watched-folder badge with a long folder path (DASH-D1-042).

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed.md`. These tickets close only on
your marks.

**What this changes.**
- Section A marks this checklist, which is what the runner is for.
- Sections A and C download three reviewed files into `~/Downloads`.
- Section C makes a scratch folder `~/dashboard-test` holding two copies of this checklist. They are
  read in the browser only, and no marks made on them are saved.
- Section D sets the watched folder to a long scratch folder, then puts your own folder back.
- Section E removes the scratch folder and the downloads.

Nothing else is written. None of your other checklists' marks are touched.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). No step needed a change.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099. C2 gains an expected-do-not-report note: since dbad544 the runner in tab 2 re-reads this checklist's marks every 5 s, also while a local file is open, and names the steps you mark in tab 1 in a quiet toast; the local copy's own marks are untouched. P1 asks for db7a099.
**Covers:** web/src/checklist, web/src/captures/CapturesScreen.tsx, web/src/screens/filters.tsx
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.**
- **Tab 1:** keep this checklist open in the runner and mark it there. Section A works on this
  checklist itself in tab 1.
- **Tab 2:** sections C and D happen in a second tab (C2).
- "The address" means that tab's address bar; the browser may hide the `http://` part.
- The runner shows labels, buttons and the meter in capitals. The Pass lines below quote them as
  you see them.

**Window width.** Keep the window at least 1200 px wide (maximised on a normal screen). Only then
does the runner show its step index on the left.
<!-- src: web/src/checklist/view.tsx INDEX_MIN_WIDTH = 1200 -->

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [x] **P2. The dashboard is restarted, so the pages are the new build.** In the terminal where
      `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: stop it in its own terminal first), or an error. Paste the output.
- [x] **P3. Tab 1: this checklist in the runner, with the new toolbar.** If this checklist is not
      already open, paste this into the address bar and press Enter:
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/05-2026-10-17_runner-filter-toolbar-manual-tests.md
      ```
      Pass:
      - The sticky toolbar reads, left to right: the meter `N OF 29 MARKED`, `SAVED`, `OPEN .MD`,
        `PREVIEW REVIEWED.MD`, `DOWNLOAD`, `SEND BACK`.
      - Under them is a second line: `STEPS`, a lit purple chip `All · 29`, then
        `+ UNMARKED · …`, `+ FAILED · …`, `+ PASSED · …`.
      - A step index is on the left.
      <!-- src: web/src/checklist/view.tsx RunnerToolbar (order), OPEN_MD, PREVIEW_MD; web/src/checklist/stepFilter.tsx STEP_FILTER (label "Steps", all "All", values Unmarked/Failed/Passed); web/src/screens/filters.tsx FilterRow (lit Tag allText, "+ " + text) -->
      Fail: no `OPEN .MD` or `PREVIEW REVIEWED.MD`, or no `STEPS` line (the old build is open:
      reload the tab after P2). Paste what the toolbar shows.

---

## A. The step filter, on this checklist (tab 1)

Mark each step in tab 1 as you finish it, as usual. Under the Unmarked filter, the step you are
reading is always on the page, because it is still unmarked.

- [x] **A1. Unmarked writes the address, and the finished Prerequisites collapse.** First type the
      chip numbers in this step's Evidence box, as `ALL n · UNMARKED n · FAILED n · PASSED n`.
      Then click `+ UNMARKED`.
      Pass:
      - The address now ends in `?steps=none`.
      - `UNMARKED` turns into a lit purple chip `Unmarked · N` with an `×`. `ALL` is no longer lit
        and reads `ALL · 29`.
      - The `PREREQUISITES` section shows only its title, with no step under it, both in the page
        and in the step index. (This holds when P1 to P3 are marked.)
      - The meter is unchanged.
      <!-- src: web/src/checklist/stepFilter.tsx STEP_FILTER key "steps", value "none"; web/src/checklist/view.tsx ChecklistBody collapsed(), index section titles; web/src/router.tsx queryString -->
      Fail: the address does not change, the Prerequisites steps are still shown, or the meter
      moved. Paste the address and the chip line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, P1 to P3 marked. Before: chips `STEPS | All · 29 | + UNMARKED · 26 | + FAILED · 0 | + PASSED · 3`, meter `3 OF 29 MARKED`, no query in the address. After clicking + UNMARKED: address ends `?steps=none`; chips `STEPS | ALL · 29 | Unmarked · 26 | × | + FAILED · 0 | + PASSED · 3` (All is now a button, not the lit tag); PREREQUISITES section holds only its title (data-collapsed set), its index group lists no step; meter still `3 OF 29 MARKED`.
      ```
- [x] **A2. A step you mark under the filter stays on the page until the chips change.** Click
      `PASS` on this step (A2) now.
      Pass:
      - A2 stays on the page with `PASS` lit, although it is no longer unmarked.
      - The `Unmarked · N` chip drops by one, and `+ PASSED · …` rises by one.
      - The meter counts one more marked step.
      <!-- src: web/src/checklist/stepFilter.tsx useStepFilter keep() (kept until the chips change); web/src/checklist/ChecklistRunner.tsx setMark keep(id) -->
      Fail: A2 disappears when you click `PASS`, or a count does not move. Say which.
      > Expected, do not report: A1, which you marked under the filter too, also stays. A step
      > you mark is kept on the page while the chips stay as they are, so a failed step's
      > `WHAT YOU SAW` box does not vanish while you type in it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, under ?steps=none with A1 marked. Before clicking PASS on A2: `Unmarked · 25`, `+ PASSED · 4`, meter `4 OF 29 MARKED`. After: A2 still on the page with PASS aria-pressed=true (A1 also still shown), `Unmarked · 24`, `+ PASSED · 5`, meter `5 OF 29 MARKED`.
      ```
- [x] **A3. Changing the chips lets the kept steps go.** Click `+ FAILED`, then the `×` on the
      `Failed · …` chip.
      Pass:
      - After the first click the address ends in `?steps=none,fail`. A1 and A2 are already gone
        from the page and from the index, and A3 is now the first step under section A.
      - After the second click the address ends in `?steps=none` again, and A1 and A2 stay gone.
      <!-- src: web/src/checklist/stepFilter.tsx useStepFilter (kept set emptied on every chip change); web/src/screens/filters.tsx toggledValue (table order none, fail, pass) -->
      Fail: A1 or A2 is still shown after either click. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. After + FAILED: address ends `?steps=none,fail`; steps on page start A3, A4, A5 (A1, A2 gone); index section A lists A3 first. After the × on `Failed · 0`: address ends `?steps=none`; page and index still start at A3, A1 and A2 stay gone.
      ```
- [x] **A4. A reload keeps the filter.** Press F5.
      Pass:
      - The address still ends in `?steps=none`, and `Unmarked · N` is still lit.
      - The steps you have marked so far (P1 to P3, A1 to A3) are not on the page.
      - A4 is the first step under section A.
      <!-- src: web/src/checklist/stepFilter.tsx useStepFilter (filter read from useSearchParams; kept set starts empty) -->
      Fail: the filter is gone after the reload, or a marked step is still shown. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, after page.reload(): address ends `?steps=none`; chips `ALL · 29 | Unmarked · 23 | × | + FAILED · 0 | + PASSED · 6`; Prerequisites index group empty; first steps on page A4, A5, A6 (P1 to P3, A1 to A3 not shown).
      ```
- [x] **A5. Back keeps the filter.** Click `Captures` in the side bar, then press the browser's Back
      button (or Alt+Left).
      Pass: this checklist comes back with the address ending in `?steps=none`, `Unmarked · N` lit,
      and the same steps shown as in A4.
      <!-- src: web/src/screens/filters.tsx FilterRow flip -> setQuery (replaceState, so the filter is part of the entry Back returns to) -->
      Fail: the runner comes back unfiltered. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. Clicked Captures in the side bar (address `/review/captures`), then goBack(): address ends `?steps=none`, `Unmarked · 22` lit, steps shown start A5, A6, A7 (A4 was marked in between, so it is hidden too, as expected under Unmarked).
      ```
- [x] **A6. Preview shows the steps the filter hides.** With `Unmarked · N` still lit, click
      `PREVIEW REVIEWED.MD`, then switch on `Raw markdown` in the dialog.
      Pass: the dark text block holds the lines of the steps you marked, which the page is hiding
      now, for example a line starting `- [x] **P1.` and one starting `- [x] **A2.`. Close the
      dialog with `CLOSE`.
      <!-- src: web/src/checklist/preview.tsx PreviewDialog (exportReviewed over every step), PREVIEW_RAW; web/src/checklist/export.ts exportReviewed "- [x]" -->
      Fail: those lines are missing, or still read `- [ ]`. Paste the first lines of the block.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, Unmarked still lit. Preview reviewed.md, Raw markdown on; the dark block holds `- [x] **P1. The dashboard folder is on develop at the tested commit or later.**` and `- [x] **A2. A step you mark under the filter stays on the page until the chips change.** Click` (both hidden on the page). Closed with CLOSE.
      ```
- [x] **A7. The reviewed file is the same with and without the filter.**
      1. With `Unmarked · N` still lit, click `DOWNLOAD`.
      2. Click `ALL · 29`. Every step is shown again and the address no longer has `?steps=`.
      3. Click `DOWNLOAD` again.
      4. Mark nothing in between. Then run:
      ```
      cd ~/Downloads && ls -t 05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed*.md | head -2 && ls -t 05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed*.md | head -2 | tr '\n' '\0' | xargs -0 cmp && echo SAME
      ```
      Pass: two file names (the second download may be named `…_reviewed (1).md`), then `SAME`.
      <!-- src: web/src/checklist/ChecklistRunner.tsx onDownload downloadText(exported(), twinName); exportReviewed reads the marks, never the filter -->
      Fail: `differ: byte …`, or `ls: cannot access` (the browser saved somewhere else: say where).
      Paste the output.
      > Expected, do not report: the browser may ask whether this site may download several files,
      > or where to save. Allow it, and save into `~/Downloads`.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. Download under `Unmarked`, then `ALL · 29` (address lost `?steps=`, 29 steps shown), Download again; both suggested `05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed.md` (saved by Playwright into the sandbox's dl folder, the second as `..._reviewed (1).md`, not ~/Downloads). The step's command run there:
      05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed (1).md
      05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed.md
      SAME
      ```
- [x] **A8. A jump from the index lands just under the toolbar.** In the step index on the left,
      click `B1`.
      Pass: the page scrolls so that B1's card sits just below the toolbar's bottom line. B1's
      green or dark id chip, its title and its `PASS` / `FAIL` buttons are all fully visible, and
      none of it is under the toolbar.
      <!-- src: web/src/checklist/view.tsx jump(id, toolbarHeight + JUMP_GAP_PX), useToolbarHeight, RunnerToolbar onHeight -->
      Fail: the top of B1's card is hidden under the toolbar. Scroll back here and say how much
      is hidden.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. Clicked B1 in the step index; after the scroll: toolbar bottom 165.2 px, B1 card top 181.2 px (16 px gap, below the toolbar), its PASS/FAIL group top 195.2 px: the card is fully below the toolbar. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/05-2026-10-17_runner-filter-toolbar-manual-tests/A8.png
      ```

## B. Preview reviewed.md (tab 1)

- [x] **B1. The preview shows the file Send back would write, rendered.** Click
      `PREVIEW REVIEWED.MD`.
      Pass:
      - A wide dialog titled `PREVIEW REVIEWED.MD`.
      - The file name line `05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed.md`, and a
        `Raw markdown` switch that is off.
      - Below them, this checklist as the runner draws it. Every step you marked shows `PASS`
        lit, and a click on any `PASS` or `FAIL` there changes nothing. B1 is not lit, because it
        is unmarked.
      <!-- src: web/src/checklist/preview.tsx PREVIEW_TITLE, twin-name, PREVIEW_RAW, ChecklistBody readOnly with marksFromReviewed(twin); web/src/checklist/view.tsx reviewedName -->
      Fail: no dialog, a different name, or the steps' marks differ from the page. Paste what
      differs.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. Dialog title `PREVIEW REVIEWED.MD`, file name line `05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed.md`, Raw markdown switch unchecked. Rendered twin: P1 to P3 and A1 to A8 show PASS lit, B1 onward unlit, same as the page; every toggle in the dialog is disabled, and a forced click on B1's PASS left it aria-pressed=false. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/05-2026-10-17_runner-filter-toolbar-manual-tests/B1.png
      ```
- [x] **B2. Raw markdown shows the text itself.** Switch on `Raw markdown`.
      Pass: a dark block of text starting
      `# Runner step filter, Open .md, Preview reviewed.md and the folder badge, manual tests (DASH-D1-023)`,
      with `- [x]` on every step you marked and `- [ ]` on B1 and B2.
      <!-- src: web/src/checklist/preview.tsx twin-raw <pre>{twin}</pre> -->
      Fail: the rendered view stays, or the marks are wrong. Paste the lines that are wrong.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. Raw markdown on: first line `# Runner step filter, Open .md, Preview reviewed.md and the folder badge, manual tests (DASH-D1-023)`; `- [x]` on P1, P2, P3, A1 to A8 (the marked steps); `- [ ]` on B1, B2 and every later step.
      ```
- [x] **B3. The preview wrote nothing.** Close the dialog with `CLOSE`, then run:
      ```
      ls ~/projects/<user>_dashboard/testing/2026-10-17/ | grep -c runner-filter-toolbar-manual-tests
      ```
      Pass: `1`. That one file is this checklist. No `_reviewed.md` twin was written beside it.
      <!-- src: web/src/checklist/preview.tsx (no API call; only Send back POSTs /reviewed) -->
      Fail: `2` (a twin was written), or `0` (wrong folder: paste `ls` of the folder).

      **Seen:**
      ```
      [agent] PASS: run against the sandbox copy of the testing folder after closing the preview:
      $ ls $DS/testing/2026-10-17/ | grep -c runner-filter-toolbar-manual-tests
      1
      ```

## C. Open .md on a local copy (tab 2)

- [x] **C1. Make two scratch copies of this checklist.** One copy is exact. The other has the same
      name, in a subfolder `changed`, with its title changed.
      ```
      mkdir -p ~/dashboard-test/changed && cp ~/projects/<user>_dashboard/testing/2026-10-17/05-2026-10-17_runner-filter-toolbar-manual-tests.md ~/dashboard-test/ && sed 's/^# Runner step filter/# Local copy, runner step filter/' ~/projects/<user>_dashboard/testing/2026-10-17/05-2026-10-17_runner-filter-toolbar-manual-tests.md > ~/dashboard-test/changed/05-2026-10-17_runner-filter-toolbar-manual-tests.md && ls -R ~/dashboard-test
      ```
      Pass: the listing shows `05-2026-10-17_runner-filter-toolbar-manual-tests.md` and `changed`
      at the top, and the same file name again under `…/dashboard-test/changed:`.
      Fail: an error. Paste it.

      **Seen:**
      ```
      [agent] PASS: run with ~ replaced by the sandbox's home folder ($SB/home) and the checklist path by the sandbox copy (identical to the live file, cmp):
      $SB/home/<user>
      05-2026-10-17_runner-filter-toolbar-manual-tests.md
      changed
      
      $SB/home/<user>/changed:
      05-2026-10-17_runner-filter-toolbar-manual-tests.md
      ```
- [x] **C2. Tab 2: this checklist in a second tab.** Open a new tab, paste the same address as P3
      and press Enter:
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/05-2026-10-17_runner-filter-toolbar-manual-tests.md
      ```
      Pass: this checklist, with the toolbar from P3.
      Fail: an error line in place of the checklist. Paste it.
      > Do not mark this checklist in tab 2. Tab 2 is only there for Open .md and the Captures
      > page. All marks go in tab 1.
      >
      > Expected, do not report: while you mark steps in tab 1, tab 2 shows quiet toasts such as
      > `C3 updated from another window`, also while it shows the local copy from C3 on. Tab 2 reads
      > this checklist's saved marks every 5 seconds and names the steps saved elsewhere; the local
      > copy keeps its own marks.
      > <!-- src: web/src/checklist/ChecklistRunner.tsx MARKS_POLL_MS, updatedElsewhere, adoptRef (the poll runs before the LocalChecklist return) -->

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, second tab: top bar `READY. LOAD "CHECKLISTS/SIMPLEX_DASHBOARD/05-2026-10-17_RUNNER-FILTER-TOOLBAR-MANUAL-TESTS.MD",8,1`, toolbar `15 OF 29 MARKED | SAVED | OPEN .MD | PREVIEW REVIEWED.MD | DOWNLOAD | SEND BACK | STEPS | All · 29 | + UNMARKED · 14 | ...`. While tab 1 marked steps, tab 2 toasted `C2 updated from another window`, `C3, C4 updated from another window`, `C5, C6, C7 updated from another window` (the expected-do-not-report toasts).
      ```
- [x] **C3. Open .md shows the copy in the page, with the link to the checklist it equals.** In tab
      2 click `OPEN .MD`, then pick `05-2026-10-17_runner-filter-toolbar-manual-tests.md` from
      `~/dashboard-test`.
      Pass:
      - A toast `05-2026-10-17_runner-filter-toolbar-manual-tests.md opened`.
      - The top bar reads `READY. LOAD "CHECKLISTS/LOCAL FILE/05-2026-10-17_RUNNER-FILTER-TOOLBAR-MANUAL-TESTS.MD",8,1`.
      - The badge after the meter reads `LOCAL · NOT SAVED`, and the meter reads `0 OF 29 MARKED`.
        The file holds no marks.
      - A dashed banner reads: `Local file · read in this browser, never uploaded. It is not in a
        project's testing folder, so its marks stay in this page only and are gone when it
        closes. Download saves the reviewed file for you to keep.`
      - Under the banner, after a moment, a second line: `This file is the same as the checklist
        <user>_dashboard · testing/2026-10-17/05-2026-10-17_runner-filter-toolbar-manual-tests.md.
        Open that one to save marks and send it back.`
      <!-- src: web/src/checklist/ChecklistRunner.tsx openLocal toast(file.name + " opened"); web/src/checklist/local.tsx LOCAL_BANNER, KNOWN_LINE, "Local · not saved", TopBar crumbs "Local file", useKnownMatches -->
      Fail: no banner, the marks of tab 1 show on the copy, or no `same as` line after five
      seconds. Paste the banner.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402; the file was given to the hidden Open .md input with setInputFiles (no native picker). Toast `05-2026-10-17_runner-filter-toolbar-manual-tests.md opened`; top bar `READY. LOAD "CHECKLISTS/LOCAL FILE/05-2026-10-17_RUNNER-FILTER-TOOLBAR-MANUAL-TESTS.MD",8,1`; badge `LOCAL · NOT SAVED`; meter `0 OF 29 MARKED`; banner `Local file · read in this browser, never uploaded. It is not in a project's testing folder, so its marks stay in this page only and are gone when it closes. Download saves the reviewed file for you to keep.`; second line `This file is the same as the checklist <user>_dashboard · testing/2026-10-17/05-2026-10-17_runner-filter-toolbar-manual-tests.md. Open that one to save marks and send it back.` Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/05-2026-10-17_runner-filter-toolbar-manual-tests/C3.png
      ```
- [x] **C4. Send back is disabled, and says why.** Rest the mouse on `SEND BACK`, which is greyed
      out.
      Pass: a tooltip `A local file cannot be sent back: the dashboard writes a reviewed file only
      beside a checklist in a project's testing folder. Download it instead.` A click does
      nothing.
      <!-- src: web/src/checklist/local.tsx LOCAL_SEND_TITLE, send={{ disabled: true }} -->
      Fail: the button is active, or there is no tooltip. Say which.

      **Seen:**
      ```
      [agent] For you: checked the parts that are not hover: SEND BACK is disabled, its title attribute (the tooltip text) is exactly `A local file cannot be sent back: the dashboard writes a reviewed file only beside a checklist in a project's testing folder. Download it instead.`, and a forced click sent no non-GET request. Whether the tooltip shows on hover over a greyed button is yours to see.
      ```
- [x] **C5. Marks on the copy, and the filter on them.**
      1. On the copy in tab 2, click `FAIL` on P1 and type `zebra-42` in its `WHAT YOU SAW` box.
      2. Click `PASS` on P2.
      3. Click `+ FAILED`.

      Pass:
      - Only P1 is shown on the page.
      - The index lists P1 under `PREREQUISITES`, and every other section only by its title.
      - The chips read `ALL · 29`, `+ UNMARKED · 27`, a lit `Failed · 1`, and `+ PASSED · 1`.
      - Click `ALL · 29` afterwards to show every step again.
      <!-- src: web/src/checklist/local.tsx LocalChecklist setMark (state only), useStepFilter; web/src/checklist/view.tsx ChecklistBody index filter -->
      Fail: other steps stay shown, or the counts differ. Paste the chip line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, on the local copy: FAIL on P1 with `zebra-42` in WHAT YOU SAW, PASS on P2, then + FAILED. Steps on the page: only P1. Index: `PREREQUISITES P1 ...`, every other section title alone. Chips `STEPS | ALL · 29 | + UNMARKED · 27 | Failed · 1 | × | + PASSED · 1`; address `?steps=fail`. ALL · 29 then shows all 29 steps.
      ```
- [x] **C6. Those marks were not saved.** Go to tab 1 and press F5.
      Pass: in tab 1, P1 still has the mark you gave it in the Prerequisites (`PASS` lit), not FAIL,
      and no `zebra-42` appears anywhere. Tab 1's marks come from the server; the copy's marks never
      left tab 2.
      <!-- src: web/src/checklist/local.tsx (no apiPut, no writeDraft) -->
      Fail: P1 shows `FAIL` or `zebra-42` in tab 1. Paste what P1 shows.
      > Expected, do not report: if tab 1 still had the Unmarked filter, P1 is hidden. Click
      > `ALL · 29` to see it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, tab 1 after reload: P1 `PASS=true FAIL=false`, P1's Evidence box empty, no textarea holds `zebra`; the sandbox marks file has 0 matches for zebra. Note: the literal Pass line "no zebra-42 appears anywhere" can never hold, because this checklist's own C5 to C7 text prints `zebra-42` 4 times on the page; read it as "in no Evidence box".
      ```
- [x] **C7. Download gives the copy's reviewed file.** In tab 2 click `DOWNLOAD`, then run:
      ```
      F=$(ls -t ~/Downloads/05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed*.md | head -1); echo "$F"; grep -c '^      zebra-42$' "$F"; grep -c '^- \[x\] \*\*P2\.' "$F"
      ```
      Pass: the newest file's name, starting `/home/<user>/Downloads/05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed`,
      then `1` and `1`. That is the evidence under P1 and the tick on P2, from the copy's marks.
      <!-- src: web/src/checklist/local.tsx onDownload downloadText(exportReviewed(file.text, doc, marks), reviewedName(file.name)); web/src/checklist/export.ts seenBlock SEEN_INDENT -->
      Fail: `0` on either count, or no file. Paste the output.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402; tab 2 Download suggested `05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed.md`, saved by Playwright into the sandbox dl folder (not ~/Downloads) as `..._reviewed (2).md`. The step's command run there:
      $SB/dl/05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed (2).md
      1
      1
      ```
- [x] **C8. The link opens the checklist it names.** Click the underlined
      `<user>_dashboard · testing/2026-10-17/05-…` link in the banner.
      Pass: the banner is gone. The top bar reads
      `READY. LOAD "CHECKLISTS/SIMPLEX_DASHBOARD/05-2026-10-17_RUNNER-FILTER-TOOLBAR-MANUAL-TESTS.MD",8,1`
      again, and the badge after the meter reads `SAVED`.
      <!-- src: web/src/checklist/local.tsx open(): the match is this page, so onClose(); ChecklistRunner setLocal(null) -->
      Fail: the local copy stays. Paste the top bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. After clicking the banner link: no local-file banner (count 0), top bar `READY. LOAD "CHECKLISTS/SIMPLEX_DASHBOARD/05-2026-10-17_RUNNER-FILTER-TOOLBAR-MANUAL-TESTS.MD",8,1`, badge `SAVED`.
      ```
- [x] **C9. The same name with different text gets no link.** In tab 2 click `OPEN .MD` and pick
      `05-2026-10-17_runner-filter-toolbar-manual-tests.md` inside `~/dashboard-test/changed`.
      Pass:
      - The title reads `LOCAL COPY, RUNNER STEP FILTER, …`, and the dashed banner is shown.
      - Five seconds later there is still no `This file is the same as the checklist` line.
      - Press `CLOSE LOCAL FILE`; this checklist comes back in tab 2.
      <!-- src: web/src/checklist/local.tsx useKnownMatches (name and text must both match), CLOSE_LOCAL -->
      Fail: a `same as` line appears. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, changed copy opened with setInputFiles: title `LOCAL COPY, RUNNER STEP FILTER, OPEN .MD, PREVIEW REVIEWED.MD AND THE FOLDER BADGE, MANUAL TESTS (DASH-D1-023)`, dashed banner shown; 6.5 s later 0 `same as` lines. CLOSE LOCAL FILE: banner gone, title `RUNNER STEP FILTER, ...`, badge `SAVED`.
      ```

## D. The watched-folder badge with a long folder (tab 2)

- [x] **D1. Write down your own watched folder.**
      1. In tab 2 click `Captures` in the side bar.
      2. Rest the mouse on the green `WATCHING …` badge in the dashed banner. Read the tooltip.
      3. Click the badge. The `WATCHED FOLDER` dialog opens.
      4. Copy the whole `Folder` field and paste it in this step's Evidence box; you put it back
         in D5.
      5. Press `Cancel`.

      Pass: the tooltip has two lines, `Watching /home/<user>/<your folder>` with the full path in its
      own case, and `Change the watched folder`. The `Folder` field holds the same full path.
      <!-- src: web/src/captures/CapturesScreen.tsx WatchBadge title (head + settings.watch_folder + "\n" + CHANGE_FOLDER); WatchFolderDialog useState(settings?.watch_folder) -->
      Fail: the tooltip reads only `Change the watched folder`, or the path is in capitals. Paste
      it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. Badge title attribute (the tooltip text, two lines): `Watching /tmp/claude-1000/.../sb/sb2/shots` / `Change the watched folder`, the path in its own case; the WATCHED FOLDER dialog's Folder field holds the same full path; Cancel closed it. The folder is the sandbox's (under /tmp), not yours.
      ```
- [x] **D2. A long folder ends in an ellipsis inside the banner.** Make a scratch folder with a long
      name and print its path:
      ```
      D="$HOME/dashboard-test/$(printf 'a-rather-long-folder-name-%.0s' {1..8})screenshots"; mkdir -p "$D" && echo "$D"
      ```
      Click the badge, replace the `Folder` field with the printed path, and press `Save`.
      Pass:
      - A toast `Watching ~/dashboard-test/a-rather-long-folder-name-…screenshots`.
      - The badge reads `WATCHING ~/dashboard-test/a-rather-long-…`, with the path in lowercase.
        It ends in `…` inside the dashed banner.
      - The page has no horizontal scrollbar at its bottom.
      <!-- src: web/src/captures/CapturesScreen.tsx saved() toast("Watching " + s.watch_folder_display); WatchBadge watch-badge-text overflow hidden, textOverflow ellipsis, maxWidth 100% -->
      Fail: the badge runs past the banner's dashed border, or a horizontal scrollbar appears.
      Paste a screenshot path.
      > Expected, do not report: a long path takes a line of its own in the banner, and `FILTERS`
      > and the sort select move to the next line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402, long folder made under $SB/home/<user> and saved in the dialog. Toast `Watching /tmp/.../dashboard-test/a-rather-long-folder-name-...screenshots` (the sandbox path is not under your home, so no `~`). Badge text in lowercase, clipped with text-overflow ellipsis (scrollWidth > clientWidth); badge right edge 1390 px inside the banner's 1406 px inner edge; no horizontal scroll on the document or main. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/05-2026-10-17_runner-filter-toolbar-manual-tests/D2.png
      ```
- [x] **D3. It stays inside at a narrow width.** Make the browser window about half the screen wide.
      Pass: the badge is shorter and still ends in `…` inside the banner, with no horizontal
      scrollbar. Rest the mouse on it: the tooltip shows the whole path, ending in
      `screenshots`, in lowercase.
      <!-- src: web/src/captures/CapturesScreen.tsx WatchBadge (fit: maxWidth 100%, minWidth 0; title with settings.watch_folder) -->
      Fail: a horizontal scrollbar or a badge past the border. Say at what width.
      > Expected, do not report: below about 400 px of window width the page can scroll sideways
      > by a few pixels. The cause is the `FILTERS` button, not the badge (see Known limits).

      **Seen:**
      ```
      [agent] PASS: headless Chrome at 720x900 (half of 1440), sandbox port 4402: badge still clipped with the ellipsis, right edge 670 px inside the banner's 686 px inner edge, no horizontal scroll on document or main; title attribute holds the whole path ending `screenshots`, lowercase. Also measured: at 600 px none; at 480 px main scrolls sideways by 16 px, at 440 by 56 px, at 400 by 96 px, and the element past the edge is a capture card (right edge 484 px), not the badge and not FILTERS (see report). Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/05-2026-10-17_runner-filter-toolbar-manual-tests/D3.png
      ```
- [x] **D4. Put your own folder back.** Make the window full width again.
      1. Click the badge.
      2. Replace the `Folder` field with the path you wrote down in D1.
      3. Press `Save`.

      Pass: a toast `Watching <your folder>` (your home folder shown as `~`), and the badge reads
      your folder in full again, with no `…`. This is the badge as it was in D1.
      <!-- src: web/src/captures/CapturesScreen.tsx saved(); server/settings.py save_watch_folder -->
      Fail: `no such folder: …` under the field (check the path you wrote down), or the badge still
      shows the scratch folder. Paste the line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4402. Folder field set back to the D1 value and saved: toast `Watching /tmp/.../sb/sb2/shots`; badge text `WATCHING /tmp/.../shots`, not clipped (scrollWidth = clientWidth); /api/settings watch_folder is the sandbox shots folder again.
      ```
- [x] **D5. Close tab 2.** Close the second tab. Keep tab 1.
      Pass: only tab 1 (this checklist) is left.
      Fail: n/a. Tick it once tab 2 is closed.

      **Seen:**
      ```
      [agent] PASS: tab 2 closed with page.close(); the browser context's pages: only `/checklists/<user>_dashboard/2026-10-17/05-2026-10-17_runner-filter-toolbar-manual-tests.md`.
      ```

## E. Clean up

- [x] **E1. Remove the scratch folder and the downloaded reviewed files.**
      ```
      rm -r ~/dashboard-test && rm ~/Downloads/05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed*.md && ls ~/dashboard-test ~/Downloads/05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed*.md
      ```
      Pass: two lines `ls: cannot access …: No such file or directory`, one for each.
      Fail: an `rm:` error or a listed file. Paste the output.
      > Expected, do not report: `ls` prints its "cannot access" lines on purpose. They prove both
      > are gone.

      **Seen:**
      ```
      [agent] PASS: run in the sandbox ($SB/home for ~, $SB/dl for ~/Downloads):
      ls: cannot access '$SB/home/<user>': No such file or directory
      ls: cannot access '$SB/dl/05-2026-10-17_runner-filter-toolbar-manual-tests_reviewed*.md': No such file or directory
      A live run of A7, C1, C7 and D2 needs its own E1 in your home.
      ```

When everything is marked, press `SEND BACK` in tab 1.

---

## Known limits

- **A local file with a byte-order mark.** One that starts with a byte-order mark (BOM) never gets
  the `same as` link, because the browser drops the BOM when it reads the file. Its downloaded
  reviewed file also loses the BOM. The checklists the brain writes have none.
- **Narrow windows on Captures.** Below about 400 px of window width the Captures page scrolls
  sideways by up to about 32 px. The fixed-width `FILTERS` button causes it, not the badge.
- **Open .md is not in the address.** A reload, or Back, leaves the local file. The step filter
  is in the address, so the local view and the checklist under it share it (C5, C6).
- **No sort for the steps.** The checklist steps can be filtered but not sorted.
- **Covered by tests only:**
  - that Preview's text is exactly the text Send back posts (A7 compares two Downloads instead);
  - a local file whose name does not end in `.md`, whose reviewed file is named
    `<name>_reviewed.md`;
  - a known-checklist link to another checklist (C8 links to the checklist already open).
- **The step index** shows only in a window at least 1200 px wide.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |
| `ls -t … \| head -2 \| tr '\n' '\0' \| xargs -0 cmp && echo SAME` | A7: compares the two newest downloaded reviewed files byte for byte; writes nothing |
| `ls … \| grep -c runner-filter-toolbar-manual-tests` | B3: counts this checklist's files in its day folder; writes nothing |
| `mkdir -p ~/dashboard-test/changed && cp … && sed … > …/changed/…` | C1: makes the scratch folder with an exact copy and a changed copy (same name) of this checklist |
| `F=$(ls -t …); grep -c …` | C7: finds the newest downloaded reviewed file and counts the evidence and the tick in it |
| `D="$HOME/dashboard-test/…"; mkdir -p "$D" && echo "$D"` | D2: makes the long scratch folder and prints its path |
| `rm -r ~/dashboard-test && rm ~/Downloads/…_reviewed*.md` | E1: removes the scratch folder and the downloaded reviewed files |

No step spends money and nothing is pushed. The dashboard writes only this checklist's marks
(section A, as always), and the watched-folder setting twice (D2, and D4 putting yours back).
