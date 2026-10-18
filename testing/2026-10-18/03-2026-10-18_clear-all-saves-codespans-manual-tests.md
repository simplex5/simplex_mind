# Clear all, required Saves, code spans, lazy screens and the Rounds label

This covers the five tickets done on your word "take care of all tickets that dont require my
input": a `Clear all` button on every list's filters (DASH-D1-064, your request); the Saves that sat
greyed with no reason now carry a star and say what they need, as New issue does (DASH-D1-062); code
written with double backticks shows as one code box (DASH-D1-051); each screen loads when first
opened, so the build is smaller, with a Reload note if a screen's code went missing after an update
(DASH-D1-052); and the Rounds rows of simplex_mind tickets read `simplex_mind` instead of
`[object Object]` (DASH-D1-066). Run it in the dashboard's checklist runner and press Send back, or
mark this file by hand and send it back as
`03-2026-10-18_clear-all-saves-codespans-manual-tests_reviewed.md`. These tickets close only on your
marks.

Nothing here writes a ticket, memory, note or setting. Every Save step presses Save on an EMPTY or
UNCHANGED field, which sends nothing; then Cancel. Only the page's address changes.

**Verified against:** 3e39ed0
**Covers:** web/src/screens/filters.tsx, web/src/screens/BoardScreen.tsx, web/src/screens/MemoryScreen.tsx, web/src/checklist/ChecklistList.tsx, web/src/rounds/RoundsScreen.tsx, web/src/notes/NotesScreen.tsx, web/src/captures/CapturesScreen.tsx, web/src/screens/memoryReview.tsx, web/src/checklist/parse.ts, server/checklist_steps.py, web/src/App.tsx, web/src/shell/ScreenBoundary.tsx
**Branch under test:** develop of `~/projects/simplex_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.** Keep this checklist open in the runner in your first tab and mark it there. Do every
step in a **second tab**.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull.

- [ ] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/simplex/projects/simplex_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e39ed0` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [ ] **P2. The dashboard is restarted, so it runs the new server code.** In the terminal where
      `simplex-dashboard` runs, press Ctrl-C, then start it again:
      ```
      simplex-dashboard
      ```
      Pass: possibly `building the web app` first, then
      `simplex-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/simplex-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `already running on http://127.0.0.1:4317` (the old server is still up: stop it in
      its own terminal first), or an error. Paste the output.
- [ ] **P3. A second tab.** Open a new browser tab, paste this into its address bar and press Enter:
      ```
      http://127.0.0.1:4317/overview
      ```
      Pass: the Overview, with `SERVER LINKED` in the side bar's footer.
      Fail: `NOT LINKED`. Paste the footer text.

---

## A. Clear all (DASH-D1-064)

- [ ] **A1. Board: one click clears the toolbar, keeps the sort and the open ticket.** Paste and
      press Enter:
      ```
      http://127.0.0.1:4317/board?project=simplex_dashboard&priority=high&type=bug&q=DASH&open.sort=created&ticket=DASH-D1-009
      ```
      A `CLEAR ALL` button sits at the end of the chip rows. Click it.
      Pass: the address becomes `/board?open.sort=created&ticket=DASH-D1-009`; Project reads
      `All projects`, the Filter box is empty, every chip is a `+` chip again; the Open column still
      sorts by `Date created`; the DASH-D1-009 panel stays open; `CLEAR ALL` is gone.
      <!-- src: web/src/screens/filters.tsx FilterRow Clear all (data-testid filter-clear-all, aria-label "Clear all filters", clearKeys); BoardScreen.tsx clearKeys q, project, considerations -->
      Fail: a filter stays, or the sort or the panel goes. Paste the address.
- [ ] **A2. A Board column clears only its own chips.** Paste and press Enter:
      ```
      http://127.0.0.1:4317/board?project=simplex_dashboard&priority=high
      ```
      Click the **Awaiting you** column's filter icon (tooltip `Filter this column`), then `+ MEDIUM`
      in the chip row that opens under it. Then click the `CLEAR ALL` inside that column's chip row
      (not the toolbar's).
      Pass: after `+ MEDIUM` the address ends `&awaiting.priority=medium` and the icon shows `1`;
      after the column's Clear all it ends `/board?project=simplex_dashboard&priority=high` again:
      the toolbar's `High` stays.
      <!-- src: web/src/screens/BoardScreen.tsx ColumnControls (column-filter-<key>), FilterRow per column -->
      Fail: the toolbar's chips or Project are cleared too. Paste the address.
- [ ] **A3. Memory: search, chips and scope cleared, sort kept.** Paste and press Enter:
      ```
      http://127.0.0.1:4317/memory?sort=importance&q=rule&type=preference,decision&imp=9-10&scope=global
      ```
      Click `CLEAR ALL`.
      Pass: the address becomes `/memory?sort=importance`; Search is empty; Scope reads `All scopes`;
      no tag is left; Sort still `Importance`; `CLEAR ALL` is gone.
      <!-- src: web/src/screens/MemoryScreen.tsx clearKeys q, scope; useOnClearAll empties the search box -->
      Fail: Search keeps `rule`, or Scope stays `global`. Paste the address.
- [ ] **A4. Checklists: the Ticket box and chips cleared, sort kept.** Paste and press Enter:
      ```
      http://127.0.0.1:4317/checklists?ticket=dash-d1-005&reviewed=no&sort=round
      ```
      Click `CLEAR ALL`.
      Pass: the address becomes `/checklists?sort=round`; the Ticket box is empty; the `No` tag is
      gone; Sort still `Round`; the `ALL` tab still active.
      <!-- src: web/src/checklist/ChecklistList.tsx clearKeys project, ticket (show is the tab, kept) -->
      Fail: the Ticket box keeps its text, or the tab changes. Paste the address.
- [ ] **A5. Nothing set, no button.** Click `Board` in the side bar.
      Pass: the address ends `/board`, and there is no `CLEAR ALL` in the toolbar.
      Fail: a `CLEAR ALL` shows with nothing chosen.

## B. Rounds: simplex_mind by name (DASH-D1-066)

- [ ] **B1. The rows name the project.** Click `Rounds` in the side bar.
      Pass: no row reads `[object Object]`; the SIMP rows read `simplex_mind · N rounds · <date>`
      (for example `simplex_mind · 3 rounds · 2026-09-06` under SIMP-D2-099 when this was written).
      <!-- src: web/src/rounds/RoundsScreen.tsx ticket row (keepProductName rendered as an element) -->
      Fail: `[object Object]` on any row. Paste one.

## C. Saves that say what they need (DASH-D1-062)

- [ ] **C1. Save note with no text.** Paste and press Enter:
      ```
      http://127.0.0.1:4317/notes?project=simplex_dashboard
      ```
      The composer's box has a `Note*` label with a star. Leave the box empty and click `SAVE NOTE`.
      Pass: Save note was clickable; `REQUIRED: WRITE THE NOTE` shows under the box and the cursor is
      in the box; no note is added to the list.
      <!-- src: web/src/notes/NotesScreen.tsx NOTE_REQUIRED "Required: write the note" -->
      Fail: Save is greyed, nothing is said, or a note appears. Paste what you saw.
- [ ] **C2. The watched-folder Save with an empty path.** Click `Captures` in the side bar, then the
      green `WATCHING ~/Pictures/Screenshots` badge. In the dialog, delete all the text in the
      starred Folder field, click `SAVE`, then click `CANCEL`.
      Pass: after Save, `REQUIRED: TYPE A FOLDER PATH` shows under the field and the cursor is in
      it; the dialog stays open; after Cancel the badge still reads
      `WATCHING ~/Pictures/Screenshots`.
      <!-- src: web/src/captures/CapturesScreen.tsx FOLDER_REQUIRED "Required: type a folder path" -->
      Fail: the dialog closes on Save, or the badge changes. Paste the badge text.
- [ ] **C3. Save correction with the text unchanged.** Click `Memory` in the side bar, then the
      `NEEDS REVIEW` tab, then any entry in the list. In its box click `FIX IT`; do not change the
      text; click `SAVE CORRECTION`, then `CANCEL`.
      Pass: after Save correction, `REQUIRED: CHANGE THE TEXT` shows under the starred Correction box
      and the cursor is in it; the entry is unchanged.
      <!-- src: web/src/screens/memoryReview.tsx CHANGE_REQUIRED "Required: change the text" -->
      Fail: a correction is written, or nothing is said. Paste what you saw.

## D. Double-backtick code (DASH-D1-051)

- [ ] **D1. This step's own text, in the runner (first tab).** Look at this sentence in the runner:
      the command ``echo '`'`` must show as ONE code box.
      Pass: in the runner, one grey code box reading `` echo '`' `` with the backtick inside it, and no
      stray backticks around it.
      <!-- src: web/src/checklist/parse.ts codeSpanAt (a run of N backticks closes at the next run of exactly N) -->
      Fail: two code boxes, or loose backticks. Paste what you see.

## E. Screens load when opened (DASH-D1-052)

- [ ] **E1. Every screen still opens.** In the second tab, click each side bar entry once:
      Overview, Issues, Checklists, Captures, Verify, Docs & notes, Sessions, Board, Rounds, Memory,
      Notes.
      Pass: each opens its screen as before; at most a brief `LOADING…` in a dashed box the first
      time; none is blank and none shows `THIS SCREEN CHANGED SINCE THE PAGE WAS LOADED`.
      <!-- src: web/src/App.tsx lazy screens, Suspense fallback screen-loading; web/src/shell/ScreenBoundary.tsx -->
      Fail: a blank page or the changed note. Name the screen.

---

## Known limits

- **A stale tab:** a tab left open while the dashboard is rebuilt, then opening a screen it had
  not loaded yet, shows `This screen changed since the page was loaded. Reload to open it.` with a
  Reload button. It is not walked here (it needs a rebuild during the run); checked in headless
  Chrome by hiding a screen's file. A screen whose own code is broken shows that note too, and a
  reload does not fix that case.
- **Needs review and Scope:** on Memory's Needs review tab, Clear all leaves the Scope filter (that
  tab does not use it); back on All entries the earlier scope is still chosen.
- **Search typed just before Clear all:** text typed in a search box in the 300 ms before a click
  on Clear all is dropped with the rest (covered by tests, too quick to walk by hand).
- **Save note with no project:** the composer always starts on a project (`simplex_mind` on the
  all-projects view), so `Required: choose a project` shows only while the project list is still
  loading (`Waiting for the project list`) or empty; covered by tests, not walked here, because
  walking it would save a real note.
- **A failing project list:** if the server stops answering the project list, the notes composer
  keeps saying `Waiting for the project list` instead of naming the failure; the side bar shows
  `NOT LINKED` then.
- **While a screen loads:** only the side bar stays; each screen draws its own top bar.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `simplex-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `simplex-dashboard` terminal | P2: stops the running server |

Nothing here writes anything, and no step spends money.
