# Capture names and Memory filters, re-test

This re-tests the two parts of checklist 03 that could not be checked. Captures: every card cut its
name to `Screenshot from 2…`, so you could not tell cards apart (your F1, "theres no way to see the
name"); each card now shows its whole name on a line of its own (DASH-D1-018). Memory: 03's C8 to
C10 used a search with no memory above importance 8, so the list was empty and C10 had no row to
compare (DASH-D1-014, DASH-D1-021). Section B uses the search `rule`, which leaves rows after every
filter. Run it in the dashboard's checklist runner and press Send back, or mark this file by hand
and send it back as `01-2026-10-18_captures-names-memory-filters-manual-tests_reviewed.md`. These
tickets close only on your marks.

Every step only reads. Nothing creates, assigns, archives or edits a capture, ticket or memory; the
only thing that changes is the page's address.

**Verified against:** 5379eb4ee7f807380aeee154778309456a360f0c
**Covers:** web/src/captures/CapturesScreen.tsx, web/src/screens/MemoryScreen.tsx, server/routes/memory.py, server/captures.py
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.** Keep this checklist open in the runner in your first tab and mark it there. Do every
step in a **second tab**, so B6's reload does not reload the runner.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `5379eb4` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [x] **P2. The dashboard is restarted, so it serves the new card.** In the terminal where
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
- [x] **P3. A second tab.** Open a new browser tab, paste this into its address bar and press Enter:
      ```
      http://127.0.0.1:4317/overview
      ```
      Pass: the Overview, with `SERVER LINKED` in the side bar's footer.
      Fail: `NOT LINKED`. Paste the footer text.

---

## A. Captures: whole names, and the sort checked by them (DASH-D1-018)

- [x] **A1. Every card shows its whole name.** Click `Captures` in the side bar. Type the first
      and the last card's names in this step's Evidence box.
      Pass: the address ends `/review/captures`; the Sort select reads `Newest first`; under each
      image the whole file name shows, wrapping onto a second line when it is long (for example
      `Screenshot from 2026-10-17 22-27-03 (copy).png`), and no name ends in `…`. The badges
      (`NEW`, `CONTEXT`) and the two icon buttons sit on the row below the name.
      <!-- src: web/src/captures/CapturesScreen.tsx CaptureCard data-testid capture-name (overflowWrap anywhere, no ellipsis); NEWEST_FIRST -->
      Fail: a name cut short with `…`, or every card reads `Screenshot from 2…`. Paste one.
      > Expected, do not report: several cards can carry the same name (four read
      > `Screenshot from 2026-10-17 22-21-12.png` when this was written). They are separate
      > captures of the same file.
- [x] **A2. Oldest first reverses the list.** In the Sort select, choose `Oldest first`.
      Pass: the address ends `/review/captures?sort=oldest`; the last card is the first one you
      wrote in A1, or the same name without ` (copy)`; the first card is the last one you wrote, or
      the same name with ` (copy)`.
      <!-- src: web/src/captures/CapturesScreen.tsx sortCaptures (by time; equal times keep their order); server/captures.py duplicate gives the copy its original's time -->
      Fail: the order does not change. Paste the first and last names.
      > Expected, do not report: a `(copy)` card has its original's time, so the two keep their
      > order in both directions. When this was written the list ran
      > `Screenshot from 2026-10-17 22-27-03 (copy).png` … `bfef9987-460a-495e-9533-22339613da02.png`
      > newest first, and `bfef9987-460a-495e-9533-22339613da02 (copy).png` …
      > `Screenshot from 2026-10-17 22-27-03.png` oldest first.

## B. Memory: filters on rows that are there, and a reload (DASH-D1-014, DASH-D1-021)

The counts below are the ones when this was written (2026-10-18). New memories can raise them; each
step checks that its count drops and stays above 0, not the exact number.

- [x] **B1. Sort by importance.** Click `Memory` in the side bar. In Sort, choose `Importance`.
      Pass: the address ends `/memory?sort=importance`; the button reads `MOST FIRST`; `imp` values
      go down from the top.
      <!-- src: web/src/screens/MemoryScreen.tsx MEMORY_SORTS importance -->
      Fail: another order. Paste the first three `imp` values.
- [x] **B2. Search `rule`.** Type `rule` in Search and wait a moment. Type the `N ENTRIES` count
      in this step's Evidence box.
      Pass: the address ends `/memory?sort=importance&q=rule`; the count drops (91 when written);
      the badges include types other than DECISION and PREFERENCE.
      <!-- src: server/routes/memory.py search() then sorted_rows -->
      Fail: the count does not drop, or the search loses the sort. Paste the address.
- [x] **B3. Two types (OR).** Click `+ DECISION`, then `+ PREFERENCE`.
      Pass: the address ends `&type=preference,decision`; every row's badge reads DECISION or
      PREFERENCE; the count is lower than B2's (79 when written).
      <!-- src: web/src/screens/MemoryScreen.tsx MEMORY_FILTERS (MEMORY_TYPES order), useMemoryPages: several types are filtered in the page and total is what is kept -->
      Fail: another type remains, or the count does not drop. Paste one row's id.
- [x] **B4. An importance band (AND).** Click `+ 9-10`.
      Pass: the address ends `&imp=9-10`; the count is lower than B3's and above 0 (7 when written);
      every row reads `imp 9` or `imp 10` and is still DECISION or PREFERENCE.
      Fail: the list is empty, or a lower importance stays. Paste the count or the row's id.
- [x] **B5. Scope.** In the `Scope` select, choose `global`.
      Pass: the address ends `&scope=global`; the count is lower than B4's and above 0 (5 when
      written); every row's right-hand label reads `global`.
      Fail: the list is empty, or a project-scoped row remains. Paste it.
- [x] **B6. A reload keeps all of it.** Type the first row's `#id` in this step's Evidence box.
      Press F5.
      Pass: the address is still
      `/memory?sort=importance&q=rule&type=preference,decision&imp=9-10&scope=global`; Search
      still `rule`; tags `preference ×`, `decision ×`, `9-10 ×`; Scope `global`; Sort `Importance`;
      the same count as B5 and the same first row.
      Fail: anything back at its default, or another first row. Paste the address.

      **Seen:**
      ```
      362
      ```

---

## Known limits

- A very long capture name makes its card taller; nothing limits the number of lines.
- The screenshot selects on the Issues and Verify screens were not checked here for cut names.
- The B counts change as memories are added; the steps check that each filter narrows the list
  and leaves rows, not the exact numbers.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |

Nothing here writes anything, and no step spends money.
