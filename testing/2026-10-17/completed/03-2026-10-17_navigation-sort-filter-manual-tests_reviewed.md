# Navigation, sort and filter, manual tests (DASH-D1-020)

This covers your report that Back "should keep you in the subsection that you're in"
(DASH-D1-005 F13, with F15 to F19). It also covers every list's sort and filter controls: Board
priority and type chips (DASH-D1-013) and each column's own sort and chips (DASH-D1-020); the
ticket panel's findings chips and notes order (DASH-D1-024); Memory's chips (DASH-D1-014) and sort
(DASH-D1-021), and the Archived view's sort (DASH-D1-027); the Checklists list's sort (DASH-D1-017)
and chips (DASH-D1-025); the Overview's sort (DASH-D1-015) and chips (DASH-D1-026); and the
Captures sort (DASH-D1-018). Run it in the dashboard's checklist runner and press Send back, or
mark this file by hand and send it back as
`03-2026-10-17_navigation-sort-filter-manual-tests_reviewed.md`. These tickets close only on your
marks.

Every step only reads. Nothing creates, archives or edits a ticket, memory, checklist or capture;
the only thing that changes is the page's address.

> **Click Board cards, do not drag them.** Since DASH-D1-035 a card moved more than 5 px with the
> button held down is a drag, and dropping it in another column changes that ticket's status in
> the brain. A plain click still opens the panel. If a card moves by accident, press Esc before
> letting go and it snaps back.
> <!-- src: web/src/screens/boardDrag.tsx BoardDnd (PointerSensor activationConstraint distance 5) -->

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). D1 now finds the list on `ALL` and types its count, D2 checks `PENDING` and back, D3 and G8 read the address without `show=all`, D8 compares with D1, and D10 names this checklist's own row, since the finished `dashboard-v1` row has a returned review and the `No` chip hides it.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099 after the slice 3 work. A4 and A14 read the card's second grey row, because Board drag (DASH-D1-035) put a project · captures · attempts · tokens · origin row above the type; the D5 note and Known limits say `No checklists match these filters` (DASH-D1-025 F1 fixed); P1 asks for db7a099; a caution says a card dragged instead of clicked changes its status; G8 clicks the row's name, not its `Rounds ·` button. Checklist 15 walks the Board's new Attempts and Tokens sorts and Origin and Going in circles chips.
**Corrected:** F3, F4 and G6 re-stamped for the Assignment chips that replaced the Show select (DASH-D1-022); `?filter=unassigned` is now `?assignment=unassigned`.
**Covers:** web/src/screens, web/src/shell/back.tsx, web/src/router.tsx, web/src/checklist/ChecklistList.tsx, web/src/captures/CapturesScreen.tsx, web/src/captures/model.ts, server/routes/memory.py, server/routes/tickets.py
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.** Keep this checklist open in the runner in your first tab and mark it there. Do
every step in a **second tab** (P3) so its Back history starts empty. "The address" means that
tab's address bar; the browser may hide the `http://` part.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [x] **P2. The dashboard is restarted, so its server and pages are the same version.** The memory
      sorts need the new server. In the terminal where `<user>-dashboard` runs, press Ctrl-C, then
      start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `already running on http://127.0.0.1:4317` (the old server is still up: stop it in
      its own terminal first), or an error. Paste the output.
- [x] **P3. A second tab on the Overview.** Open a new browser tab, paste this into its address
      bar and press Enter:
      ```
      http://127.0.0.1:4317/overview
      ```
      Pass: the Overview, `SERVER LINKED` in the side bar's footer, and no Back arrow left of
      `READY. LOAD "OVERVIEW",8,1` at the top.
      <!-- src: web/src/shell/Shell.tsx NavFooter "Server linked"; web/src/shell/back.tsx BackButton returns null at depth 0 off a subsection -->
      Fail: `NOT LINKED`, or a Back arrow is already there. Paste the footer text.

---

## A. Board: toolbar chips and each column's own sort and chips

- [x] **A1. Open the Board.** Click `Board` in the side bar.
      Pass: the address ends `/board`, and a Back arrow now sits left of `READY. LOAD "BOARD",8,1`.
      <!-- src: web/src/shell/Shell.tsx onNav -> navigateIfNew; web/src/shell/back.tsx BackButton -->
      Fail: no Back arrow, or another address. Paste the address.
- [x] **A2. A priority chip.** In the toolbar's PRIORITY group, click `+ HIGH`.
      Pass: the address ends `/board?priority=high`; the chip is now a purple tag `High ×`; every
      card's priority badge reads `HIGH`.
      <!-- src: web/src/screens/filters.tsx FilterRow, toggledValue; BoardScreen.tsx BOARD_FILTERS -->
      Fail: the address does not change, or a card of another priority stays. Paste the address.
- [x] **A3. A second chip in the same group adds (OR).** Click `+ CRITICAL`.
      Pass: the address ends `/board?priority=critical,high` (in the chips' order, not the clicking
      order); cards are CRITICAL or HIGH.
      <!-- src: web/src/screens/filters.tsx toggledValue keeps the table's order -->
      Fail: only one priority is shown, or the address reads `high,critical`. Paste it.
- [x] **A4. A chip in another group narrows (AND).** In the TYPE group, click `+ BUG`.
      Pass: the address ends `/board?priority=critical,high&type=bug`; every card's second grey line
      (under the project · captures · attempts · tokens · origin row) starts with `bug`, and every
      badge is CRITICAL or HIGH.
      <!-- src: web/src/screens/filters.tsx applyFilters (OR within a group, AND across); web/src/screens/BoardScreen.tsx TicketCard (meta-row, then the ticket_type row) -->
      Fail: a card of another type or priority. Paste its id.
      > Expected, do not report: a column can read `EMPTY` when no ticket in it matches.
- [x] **A5. Clear the chips.** Press the `×` on `Critical`, `High` and `Bug`.
      Pass: the address ends `/board`, and the toolbar shows only `+` chips.
      Fail: a key stays in the address. Paste it.
- [x] **A6. One project.** In the toolbar's `Project` select, choose `<user>_dashboard`.
      Pass: the address ends `/board?project=<user>_dashboard`, and every card id starts `DASH-`.
      Fail: other ids remain. Paste one.
- [x] **A7. The Open column's own sort: Date created.** Each column head has its own small sort
      select, an arrow and a filter icon. In the **Open** column's select, choose `Date created`.
      Pass: the address ends `/board?project=<user>_dashboard&open.sort=created`; the Open
      column's ids count down top to bottom (ids are numbered in creation order, so this is newest
      first); hovering its arrow shows `Newest first`; the other four columns' selects still read
      `Priority`.
      <!-- src: web/src/screens/BoardScreen.tsx COLUMN_SORTS, columnPrefix; web/src/screens/sort.tsx SortControls prefix, DirButton compact -->
      Fail: another column reorders too, or the address has no `open.sort`. Paste the address.
      > Expected, do not report: in a narrow column the select's text is cut short (`Date cre…`).
      > The full name is in its dropdown.
- [x] **A8. The Open column's arrow.** Click the Open column's arrow.
      Pass: the address adds `&open.dir=asc`; the Open ids now count up; hovering the arrow shows
      `Oldest first`.
      Fail: nothing reorders. Paste the address.
- [x] **A9. Last updated.** In the Open column's select, choose `Last updated`. Write the top
      card's id in this step's Evidence box
      Pass: the address ends `/board?project=<user>_dashboard&open.sort=updated` (`open.dir` is
      gone: a new sort starts in its own direction); hovering the arrow shows `Newest first`.
      <!-- src: web/src/screens/sort.tsx SortControls onChange sets dir null -->
      Fail: `open.dir=asc` stays in the address. Paste it.

      **Seen:**
      ```
      DASH-D1-062
      ```
- [x] **A10. Reverse it.** Click the Open column's arrow.
      Pass: the id you wrote in A9 is now at the bottom of the Open column, and the address ends
      `&open.dir=asc`.
      Fail: the id is still at the top. Paste the address.
      > Expected, do not report: cards show no dates, so this step checks the order only by
      > reversal. Two tickets updated in the same second can keep their order.
- [x] **A11. Priority, the brain's order.** In the Open column's select, choose `Priority`.
      Pass: the address ends `&open.sort=priority`; hovering the arrow shows `Critical first`;
      top to bottom the badges never rise (critical, then high, medium, low), and within one
      priority the ids count up (oldest first).
      <!-- src: web/src/screens/BoardScreen.tsx COLUMN_SORTS priority: rank, then byCreated ascending -->
      Fail: a higher priority below a lower one. Paste the two ids.
- [x] **A12. A column's chip row.** In the **Awaiting you** column head, click the filter icon
      (its tooltip reads `Filter this column`).
      Pass: a PRIORITY and a TYPE chip row opens under that head only. The address does not change
      (opening the row is not saved).
      <!-- src: web/src/screens/BoardScreen.tsx ColumnControls -->
      Fail: the row opens in every column, or under the toolbar. Paste what you saw.
- [x] **A13. A chip for that column only.** Write the Open column's count badge in this step's Evidence box. In
      the Awaiting you chip row, click `+ MEDIUM`.
      Pass: the address adds `&awaiting.priority=medium`; every Awaiting you card is MEDIUM; its
      count badge equals its number of cards; the filter icon shows `1`; the Open count is still
      the number you wrote.
      <!-- src: web/src/screens/BoardScreen.tsx columnFilters, chosenCount -->
      Fail: the Open column is filtered too, or the icon shows no number. Paste the address.

      **Seen:**
      ```
      41
      ```
- [x] **A14. AND across that column's groups.** In the same row, click `+ FEATURE`.
      Pass: the address adds `&awaiting.type=feature`; every Awaiting you card is MEDIUM and its
      second grey line starts `feature`; the icon shows `2`.
      Fail: a card of another type stays. Paste its id.
      > Expected, do not report: the column may read `EMPTY` and count `0`.
- [x] **A15. Close the row, keep the chips.** Click the Awaiting you filter icon again.
      Pass: the chip row closes, the icon still shows `2`, and the cards do not change.
      Fail: the chips are cleared. Paste the address.
- [x] **A16. A reload keeps the board.** Press F5.
      Pass: the same address, still with `open.sort=priority` and both `awaiting.` keys; Project
      still `<user>_dashboard`; the Awaiting you icon shows `2` with the same cards.
      Fail: any of these back at its default. Paste the address.
      > Expected, do not report: the chip row is closed after the reload. Only the chips
      > themselves are kept.

## B. Ticket panel: findings by state, notes order

- [x] **B1. Find DASH-D1-005.** Click `Board` in the side bar, then type `DASH-D1-005` in the
      toolbar's `Filter` box.
      Pass: the address ends `/board?q=DASH-D1-005`, and only the card DASH-D1-005 is shown.
      Fail: other cards remain. Paste the address.
- [x] **B2. Open its panel.** Click the card.
      Pass: the panel opens on the right; the address adds `&ticket=DASH-D1-005`; under
      `FINDINGS · 22` a STATE row reads `+ OPEN · 0`, `+ FIXED · 17`, `+ ACCEPTED LIMIT · 4`,
      `+ WON'T FIX · 1`, `+ MOVED · 0` (the counts when this was written; they always add up to
      the number after `FINDINGS ·`).
      <!-- src: web/src/screens/BoardScreen.tsx TicketPanel FINDING_FILTERS, valueCounts; filters.tsx FilterRow counts -->
      Fail: no chip row, or counts that do not add up. Paste the row.
- [x] **B3. One state.** Click `+ ACCEPTED LIMIT`.
      Pass: the address adds `&f.state=accepted_limit`; the header reads `FINDINGS · 4 OF 22`;
      only F8, F9, F21 and F22 are listed, each with an `accepted_limit` badge.
      Fail: other findings remain. Paste the header.
- [x] **B4. Two states (OR).** Click `+ WON'T FIX`.
      Pass: the address now has `f.state=accepted_limit,wont_fix`; the header reads
      `FINDINGS · 5 OF 22`, and F20 is added.
      Fail: the list empties or does not grow. Paste the header.
- [x] **B5. Clear them.** Press the `×` on both tags.
      Pass: `f.state` is gone from the address, and the header reads `FINDINGS · 22` again.
      Fail: findings stay hidden. Paste the address.
- [x] **B6. Notes oldest first.** The NOTES head has a `NEWEST FIRST` button, and the top note
      carries the latest time. Write that time in this step's Evidence box. Click the button.
      Pass: the address adds `&notes=oldest`; the button reads `OLDEST FIRST`; the top note is
      `2026-10-17 03:09:24`, starting `Dispatched 2026-10-17: gameplay-implementer`.
      <!-- src: web/src/screens/BoardScreen.tsx TicketPanel NOTES_KEY, DirButton testId notes-dir -->
      Fail: the order does not change. Paste the top note's time.
- [x] **B7. A reload keeps the panel.** Press F5.
      Pass: the panel reopens on DASH-D1-005 with `OLDEST FIRST` and the same top note.
      Fail: the notes are back to newest first, or the panel is closed. Paste the address.

      **Seen:**
      ```
      it said newest first
      ```
- [x] **B8. Close.** Press the panel's `×`.
      Pass: the panel closes, and the address ends `/board?q=DASH-D1-005&notes=oldest`.
      <!-- src: web/src/router.tsx closeItem, popstate carry-forward (R-D17) -->
      Fail: the panel stays, or the Filter box is cleared. Paste the address.
      > Expected, do not report: `notes=oldest` stays in the address and applies to the next
      > ticket you open. A findings chip stays the same way. Each chip shows its count, so you can
      > see what is set.

## C. Memory and Archived

- [x] **C1. Memory's default sort.** Click `Memory` in the side bar.
      Pass: the address ends `/memory`; Sort reads `Date created` with a `NEWEST FIRST` button;
      the dates on the rows' bottom lines go down from top to bottom.
      <!-- src: web/src/screens/MemoryScreen.tsx MEMORY_SORTS, memorySort; server/routes/memory.py SORTS -->
      Fail: rows ordered by `imp` instead (the old order). Paste the first three dates.
- [x] **C2. Oldest first.** Click `NEWEST FIRST`.
      Pass: the address ends `/memory?dir=asc`; the button reads `OLDEST FIRST`; the dates go up.
      Fail: nothing reorders. Paste the address.
- [x] **C3. The whole list is sorted, not one page.** Scroll to the bottom of the list. Write the
      date of the last row above `LOAD MORE` in this step's Evidence box. Click `LOAD MORE`.
      Pass: the row just below the old bottom has the same or a later date than the one you
      wrote, and the count `N ENTRIES` at the top does not change.
      <!-- src: server/routes/memory.py list_memory: every_entry, sorted_rows, then the slice -->
      Fail: the next rows start again from an earlier date. Paste the two dates.
- [x] **C4. Last updated.** In Sort, choose `Last updated`.
      Pass: the address ends `/memory?sort=updated`; each row's bottom line now also reads
      `updated YYYY-MM-DD`, and those dates go down.
      <!-- src: web/src/screens/MemoryScreen.tsx MemoryRow byUpdated -->
      Fail: no `updated` dates, or they are out of order. Paste the first three.
      > Expected, do not report: many rows read `updated 2026-07-04`. The brain also changes
      > `updated_at` when it re-embeds a memory (DASH-D1-021 F1, ticketed in the brain).
- [x] **C5. Importance.** In Sort, choose `Importance`.
      Pass: the address ends `/memory?sort=importance`; the button reads `MOST FIRST`; `imp`
      values go down, starting at `imp 10`.
      Fail: other order. Paste the first three `imp` values.
- [x] **C6. A search keeps the sort.** Type `dashboard` in Search and wait a moment.
      Pass: the address ends `/memory?sort=importance&q=dashboard`; the `N ENTRIES` count at the
      top drops; `imp` still goes down.
      <!-- src: server/routes/memory.py search() then sorted_rows -->
      Fail: the search loses the sort. Paste the address.
- [x] **C7. Type chips (OR).** Click `+ DECISION`, then `+ PREFERENCE`.
      Pass: the address adds `&type=preference,decision`; every row's badge reads DECISION or
      PREFERENCE.
      <!-- src: web/src/screens/MemoryScreen.tsx MEMORY_FILTERS, MEMORY_TYPES order -->
      Fail: other types remain. Paste one row's id.
- [x] **C8. An importance band (AND).** Click `+ 9-10`.
      Pass: the address adds `&imp=9-10`; every row reads `imp 9` or `imp 10`, and is still a
      decision or preference.
      Fail: a lower importance stays. Paste the row's id.
- [x] **C9. Scope.** In the `Scope` select, choose `global`.
      Pass: the address adds `&scope=global`, and every row's right-hand label reads `global`.
      Fail: project-scoped rows remain. Paste one.
- [ ] **C10. A reload keeps Memory.** Write the first row's `#id` in this step's Evidence box. Press F5.
      Pass: the same address; Search still `dashboard`; tags `preference ×`, `decision ×`,
      `9-10 ×`; Scope `global`; Sort `Importance`; the same first row.
      Fail: anything back at its default. Paste the address.

      **Seen:**
      ```
      nothing shows with these filters so no id
      ```
- [x] **C11. The Archived view sorts by the date archived.** Click `Memory` in the side bar, then
      the `ARCHIVED` tab.
      Pass: the address ends `/memory?view=archived`; Sort reads `Date archived` with
      `NEWEST FIRST`; each row has a line `Archived YYYY-MM-DD · <reason>`, and those dates go
      down. When this was written there were 12.
      <!-- src: web/src/screens/MemoryScreen.tsx ARCHIVED_SORTS, retiredLine; server/routes/memory.py ARCHIVED_SORTS -->
      Fail: Sort reads `Date created`, or the archive dates are out of order. Paste the first
      three.
      > Expected, do not report: every archived entry has a date today. One without a retire note
      > would read `Archived — ·` and sort last in both directions (tested in code).
- [x] **C12. Archived, oldest first.** Click `NEWEST FIRST`.
      Pass: the address adds `&dir=asc`, and the archive dates go up.
      Fail: nothing reorders. Paste the address.
- [x] **C13. The memory sorts apply in Archived too.** In Sort, choose `Date created`.
      Pass: the address ends `/memory?view=archived&sort=created`; the rows' creation dates (the
      date at the start of the bottom line) go down.
      Fail: the archive order stays. Paste the address.

## D. Checklists list

- [x] **D1. The default sort.** Click `Checklists` in the side bar.
      Pass: the address ends `/checklists`; the `ALL` tab is active (finished checklists show by
      default, DASH-D1-056); Sort reads `Date` with `NEWEST FIRST`; within each project group the
      dates go down, and DONE rows come after the PENDING ones. Type the ALL tab's count in this
      step's Evidence box.
      <!-- src: web/src/checklist/ChecklistList.tsx ChecklistList (show defaults to all), CHECKLIST_SORTS, groupChecklists -->
      Fail: other order. Paste the group and dates.
- [x] **D2. Pending, then All again.** Click the `PENDING` tab, look at the list, then click the
      `ALL` tab.
      Pass: after PENDING the address ends `/checklists?show=pending` and no row carries `DONE`;
      after ALL the address ends `/checklists` again and the DONE rows are back.
      <!-- src: web/src/checklist/ChecklistList.tsx Tabs onChange (pending sets show=pending, all removes the key) -->
      Fail: DONE rows under PENDING, or `show=` left in the address after ALL. Paste the address.
- [x] **D3. Round.** In Sort, choose `Round`.
      Pass: the address ends `/checklists?sort=round`; the button reads `HIGHEST FIRST`; among each
      group's pending rows the `ROUND NN` numbers go down; rows without a round come last.
      Fail: other order. Paste the group.
- [x] **D4. Lowest first.** Click `HIGHEST FIRST`.
      Pass: the address adds `&dir=asc`; the button reads `LOWEST FIRST`; round numbers go up, and
      rows without a round are still last.
      Fail: unnumbered rows jump to the top. Paste the address.
- [x] **D5. Stale.** Click `+ STALE`.
      Pass: the address adds `&stale=yes`, and every row carries a `STALE · N COMMITS` badge.
      <!-- src: web/src/checklist/ChecklistList.tsx CHECKLIST_FILTERS stale: commits_since > 0 -->
      Fail: a row without that badge. Paste its name.
      > Expected, do not report: if no checklist is stale, the list reads
      > `No checklists match these filters` in a dashed box instead of rows.
      > <!-- src: web/src/checklist/ChecklistList.tsx NONE_MATCH -->
- [x] **D6. Cites closed.** Press `×` on `Stale`, then click `+ CITES CLOSED`.
      Pass: the address has `closed=yes` and no `stale`; every row carries `CITES CLOSED`.
      Fail: a row without it. Paste its name.
- [x] **D7. Reviewed returned: yes.** Press `×` on `Cites closed`, then in REVIEWED RETURNED
      click `+ YES`.
      Pass: the address has `reviewed=yes`; every row carries `REVIEWED`.
      <!-- src: web/src/checklist/ChecklistList.tsx CHECKLIST_FILTERS reviewed: reviewed_exists -->
      Fail: a row without it. Paste its name.
- [x] **D8. Yes or no is everything (OR).** Click `+ NO`.
      Pass: the address has `reviewed=yes,no`, and the ALL tab's count equals the one in D1's
      Evidence box.
      Fail: another count. Paste both.
- [x] **D9. Not returned.** Press `×` on `Yes`.
      Pass: the address has `reviewed=no`, and no row carries `REVIEWED`.
      Fail: a reviewed row remains. Paste its name.
- [x] **D10. By ticket id.** Type `dash-d1-005` (lower case on purpose) in the `Ticket` box.
      Pass: the address adds `&ticket=dash-d1-005`; every row's ticket line contains `DASH-D1-005`,
      and this checklist's own row (round 03, `navigation-sort-filter`, 2026-10-17) is one of them.
      <!-- src: web/src/checklist/ChecklistList.tsx matchTicket (case-blind substring of ticket_ids); the finished dashboard-v1 row is hidden here because it has a returned review and REVIEWED RETURNED is `No` -->
      Fail: no rows, or a row without DASH-D1-005. Paste the address.
- [x] **D11. A reload keeps the list.** Press F5.
      Pass: the same address; `ALL` active; Ticket box `dash-d1-005`; tag `No ×`; Sort `Round`
      with `LOWEST FIRST`.
      Fail: any back at its default. Paste the address.

## E. Overview

- [x] **E1. The default sort.** Click `Overview` in the side bar.
      Pass: the address ends `/overview`; Sort reads `Name (A–Z)` with an `A–Z` button; the cards
      run alphabetically, `app_test2` first.
      <!-- src: web/src/screens/OverviewScreen.tsx PROJECT_SORTS -->
      Fail: another order. Paste the first three names.
- [x] **E2. Z to A.** Click `A–Z`.
      Pass: the address ends `/overview?dir=desc`; the button reads `Z–A`; `<user>_mind` is first.
      Fail: other order. Paste the first name.
- [x] **E3. Last modified.** In Sort, choose `Last modified`. Write the first two card names
      in this step's Evidence box
      Pass: the address ends `/overview?sort=modified`; the button reads `NEWEST FIRST`; the first
      cards are the projects worked on most recently (today, <user>_dashboard or <user>_mind).
      Fail: still alphabetical. Paste the first three names.
- [x] **E4. Has tickets awaiting you.** Write the number after `PROJECTS ·` in this step's Evidence box. Click
      `+ HAS TICKETS AWAITING YOU`.
      Pass: the address adds `&awaiting=yes`; every card's AWAITING YOU readout is 1 or more, and
      `PROJECTS ·` shows fewer than you wrote.
      <!-- src: web/src/screens/OverviewScreen.tsx PROJECT_FILTERS awaiting: awaiting_you > 0 -->
      Fail: a card with `0` remains. Paste its name.
- [x] **E5. And has pending checklists.** Click `+ HAS PENDING CHECKLISTS`.
      Pass: the address adds `&pending=yes`; every card shows 1 or more under both AWAITING YOU and
      PENDING CHECKLISTS.
      Fail: a card with `0` in either. Paste its name.
- [x] **E6. Active project only.** Press `×` on both tags, then click `+ ACTIVE PROJECT ONLY`.
      Pass: the address is `/overview?sort=modified&active=yes`; exactly one card, with the
      `ACTIVE` badge, and its name is the one after `<user>_mind ·` above OVERVIEW.
      <!-- src: server/routes/projects.py project_rows active = project_resolver.get_active_project(); OverviewScreen.tsx overview-label -->
      Fail: several cards, or a card without ACTIVE. Paste the names.
      > Expected, do not report: the active project follows the branch the <user>_mind folder is
      > checked out on. On master or develop there is none, and the page reads
      > `No projects match the filters`.
- [x] **E7. Hide missing folders.** Press `×` on `Active project only`, then click
      `+ HIDE MISSING FOLDERS`.
      Pass: the address adds `&missing=hide`, and no dashed `FOLDER MISSING` card is shown.
      Fail: a FOLDER MISSING card remains. Paste its name.
      > Expected, do not report: every registered folder exists on this machine today, so the
      > number of cards does not change. Hiding a missing one is covered by the tests.
- [x] **E8. A reload keeps the Overview.** Press F5.
      Pass: the same address; Sort `Last modified`; tag `Hide missing folders ×`.
      Fail: either back at its default. Paste the address.

## F. Captures

- [ ] **F1. Newest first by default.** Click `Captures` in the side bar. Write the first and the
      last card's names in this step's Evidence box
      Pass: the address ends `/review/captures`, and the Sort select reads `Newest first`.
      <!-- src: web/src/captures/CapturesScreen.tsx NEWEST_FIRST, sortCaptures -->
      Fail: another address or select value. Paste it.
      > If fewer than two captures are shown, press PrtSc twice, wait 10 seconds and start F1
      > again.

      **Seen:**
      ```
      theres no way to see the name
      ```
- [x] **F2. Oldest first.** In the Sort select, choose `Oldest first`.
      Pass: the address ends `/review/captures?sort=oldest`; the first card is the one you wrote
      as last, and the last card is the one you wrote as first.
      Fail: the order does not change. Paste the address.
- [x] **F3. Unassigned.** Click `FILTERS` in the banner, then in the ASSIGNMENT group click
      `+ UNASSIGNED`.
      Pass: the address ends `?sort=oldest&assignment=unassigned`; the chip is now a purple tag
      `Unassigned · N ×`; every card's select reads `Unassigned`.
      <!-- src: web/src/captures/model.ts captureFilters ASSIGNMENT_KEY; web/src/screens/filters.tsx FilterRow, toggledValue; web/src/router.tsx setQuery appends a new key -->
      Fail: an assigned card remains, or the address has no `assignment=unassigned`. Paste its
      name or the address.
- [x] **F4. A reload keeps both.** Press F5.
      Pass: the same address; the chip row is open with the `Unassigned · N ×` tag, and the Sort
      select reads `Oldest first`.
      <!-- src: web/src/captures/CapturesScreen.tsx useState(() => FILTER_KEYS.some((k) => query.has(k))) -->
      Fail: either back at its default. Paste the address.

## G. Back and reload across screens (DASH-D1-005 F13 to F19)

- [x] **G1. A board to come back to.** Click `Board` in the side bar; choose `<user>_dashboard`
      in Project; scroll the board down until the column heads are out of sight.
      Pass: the address ends `/board?project=<user>_dashboard`.
      Fail: another address. Paste it.
      > If the board is too short to scroll, write `no scroll` in this step's Evidence box and skip the scroll part of G4.
- [x] **G2. Open a ticket.** Click any card. Write its id in this step's Evidence box
      Pass: its panel opens, and the address adds `&ticket=` with that id.
      Fail: no panel. Paste the address.

      **Seen:**
      ```
      DASH-D1-048
      ```
- [x] **G3. Leave for another screen.** Click `Memory` in the side bar.
      Pass: the address ends `/memory`.
      Fail: the Board stays. Paste the address.
- [x] **G4. Back returns to the subsection you were in (your F13).** Press the Back arrow (top
      left).
      Pass: the Board with Project `<user>_dashboard`, the panel of the ticket from G2 open, and
      the board scrolled where you left it.
      <!-- src: web/src/shell/back.tsx goBack -> history.back(); web/src/router.tsx useScrollMemory -->
      Fail: the Board at its defaults, the panel closed, or scrolled to the top. Paste the address.
- [x] **G5. Back again closes the panel.** Press Back.
      Pass: the panel closes; the address ends `/board?project=<user>_dashboard`; the scroll is
      kept.
      Fail: the Board resets. Paste the address.
- [x] **G6. Close leaves no dead Back press (F15).** Click any card, press the panel's `×`, then
      press Back once.
      Pass: that one Back leaves the Board for the Captures screen you came from, at
      `/review/captures?sort=oldest&assignment=unassigned`.
      <!-- src: web/src/router.tsx closeItem: history.back() when the item was opened from the list -->
      Fail: Back first shows the Board again, or a press does nothing. Paste the address.
- [x] **G7. Changes made while a panel is open are kept when Back closes it (F16).** Click
      `Board` in the side bar and open any card. While the panel is open, type `nav` in Filter and
      click `+ HIGH`. Press Back.
      Pass: the panel closes; Filter still reads `nav`; `High ×` is still chosen; the address ends
      `/board?q=nav&priority=high`.
      <!-- src: web/src/router.tsx popstate handler: "One step back from an item … the list as it is now" -->
      Fail: the Filter is empty or the chip is gone. Paste the address.
- [x] **G8. Back from a checklist returns to the list as it was.** Click `Checklists` in the side
      bar (it opens on `ALL`), and type `dash-d1-005` in Ticket. Click the `dashboard-v1` row's name
      (not a `Rounds ·` button at its right edge; do not mark anything in it), then press Back.
      Pass: the list again, the address ending `/checklists?ticket=dash-d1-005`, with `ALL`
      active and the Ticket box filled.
      Fail: the list at its defaults. Paste the address.
- [x] **G9. A memory reached by a direct link.** Paste this into the address bar and press Enter:
      ```
      http://127.0.0.1:4317/memory?id=315
      ```
      Pass: the detail of `#315`, with a `SUPERSEDES` part listing `#235`.
      <!-- src: web/src/screens/MemoryScreen.tsx ChainRows label "Supersedes" -->
      Fail: no chain part. Paste the detail's first line.
- [x] **G10. Follow the chain.** Click the `#235` row.
      Pass: the address ends `/memory?id=235`; the detail shows `Superseded` and the line
      `Replaced by #315: archive that one instead`.
      <!-- src: web/src/screens/MemoryScreen.tsx EntryActions "Replaced by #" + head + ": archive that one instead" -->
      Fail: still #315. Paste the address.
- [x] **G11. Back returns to the entry you followed it from (F19).** Press Back.
      Pass: the detail of `#315` again, address `/memory?id=315`.
      Fail: the list without a selection. Paste the address.
- [x] **G12. With no history left, Back goes to the list (the parent).** Press Back.
      Pass: the address ends `/memory`; the right side reads `SELECT AN ENTRY`; the Back arrow is
      gone.
      <!-- src: web/src/shell/back.tsx goBack -> parentOf("/memory", "?id=…") with replace -->
      Fail: the browser leaves the dashboard. Paste where you landed.
- [x] **G13. Close on a ticket reached by a direct link closes it in place.** Paste and press Enter:
      ```
      http://127.0.0.1:4317/board?project=<user>_dashboard&ticket=DASH-D1-005
      ```
      Then press the panel's `×`.
      Pass: the panel closes; the address ends `/board?project=<user>_dashboard`; the Back arrow
      is gone.
      <!-- src: web/src/router.tsx closeItem: setQuery({ticket: null}) when not opened from the list -->
      Fail: the tab goes back to the Memory page, or the Project resets. Paste the address.
- [x] **G14. A checklist reached by a direct link goes Back to its project's list.** Paste and
      press Enter:
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/01-2026-10-17_dashboard-v1-manual-tests.md
      ```
      Then press Back (do not mark anything).
      Pass: the address ends `/checklists?project=<user>_dashboard`, with the list showing the
      <user>_dashboard group only.
      <!-- src: web/src/shell/back.tsx parentOf runner -> "/checklists?project=" -->
      Fail: the browser leaves the dashboard, or all projects show. Paste the address.
- [x] **G15. Memory past its first page comes back as long as it was (F18).** Click `Memory` in
      the side bar, click `LOAD MORE` once, scroll near the bottom and click an entry there. Write
      its `#id` in this step's Evidence box. Click `Board` in the side bar, then press Back twice.
      Pass: the Memory list with no entry selected, scrolled so that the entry you wrote is in
      view, without pressing LOAD MORE again.
      <!-- src: web/src/screens/MemoryScreen.tsx useMemoryPages ROWS_VALUE (memoryRows) -->
      Fail: only the first 50 rows, or scrolled to the top. Paste what you saw.

      **Seen:**
      ```
      317
      ```

---

## Known limits

- At 1440 px the Board toolbar wraps onto two rows (DASH-D1-005 F8), and with the 440 px ticket
  panel open the Board scrolls sideways (F9).
- A project whose ticket read fails gets a partial Last modified date with no sign of it on the
  Overview (DASH-D1-005 F21). Close on a ticket reached by a ticket-to-ticket link would show the
  previous ticket (F22; no such links exist yet).
- Last updated also moves when the brain re-embeds a memory; many entries show 2026-07-04 from a
  reindex. Ticketed in the brain (DASH-D1-021 F1).
- A Board column's chip row is closed after a reload or a return; the chips themselves are kept.
  In a 200 px column the sort select cuts its text short.
- The panel's findings chips and notes order stay set from one ticket to the next.
- Board cards and capture cards show no dates, so their date sorts are checked here by id order and
  by reversal only.
- Not walked here, covered by tests only:
  - the Board's Consideration chip showing open considerations, including in the Open column's own
    chips;
  - the Done column's sorts;
  - an archived memory without a retire note sorting last;
  - the server refusing an unknown sort or direction.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |

Nothing here writes anything, and no step spends money.
