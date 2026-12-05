# Memory Archive and Restore, manual tests (DASH-D1-012)

This covers archiving and restoring a memory from the dashboard's Memory screen (DASH-D1-012):
- the Archive button on a selected memory, and its dialog with an optional reason and the default
  one;
- the toast's Undo, which now stays about 8 seconds and waits while the pointer is on it;
- the Archived view, with each entry's reason and date and its Restore;
- a superseded memory's `Replaced by` line, which says restore or archive by the state of the entry
  that replaced it;
- the `1 entry` count;
- the archived list's sorts (Date archived by default, Date created, Last updated, Importance;
  DASH-D1-027) and its filters;
- recall no longer showing an archived memory.

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `08-2026-10-17_memory-archive-manual-tests_reviewed.md`. This ticket closes only on your
marks.

**What this changes.**
- You write two throwaway memories: A1 writes one, and E1 writes a second that replaces it. Only
  these two are archived or restored. None of your own memories is changed; the Archived view only
  shows them.
- At the end the second one is archived with the reason `checklist cleanup`. The first one is
  closed as replaced by the second.
- Nothing is ever deleted. Both rows stay in memory.db, inactive, and `<user> memory read --id`
  still shows them (F3).

**Verified against:** 3f484d2c16cbcd6e1667de0a170d81a11ee4be7c
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099 for Memory's Needs review (DASH-D1-034). The probe, written by the CLI with source `session`, now carries a yellow `REVIEW` badge in B1 and a dashed Correct / Fix it / Wrong box on its card in B2; B2, C1 and E3 say to press the `ARCHIVE` under the text, not `WRONG`; D4 quotes the Restore line as recall now judges the entry; E2 clicks `ALL ENTRIES`, the tab that replaced `ACTIVE`; the src comments name archiveLine() and restoreLine() in memoryModel.ts. P1 asks for db7a099.
**Covers:** web/src/screens/MemoryScreen.tsx, web/src/screens/memoryModel.ts, web/src/screens/memoryDialogs.tsx, web/src/screens/memoryReview.tsx, server/routes/memory.py, server/memory_reviewed.py, web/src/shell/toast.tsx
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**One terminal, two tabs.**
- **One terminal:** run every command in the same terminal window. A1 and E1 keep the new
  memories' ids in the shell variables `$N` and `$M`, and later commands use them. If you close
  the terminal, open a new one, type `N=` followed by the number you wrote in A1, and press Enter.
  Do the same for `M=` and the number from E1.
- **Tab 1:** keep this checklist open in the runner and mark it there.
- **Tab 2:** do the Memory steps in a second tab (B1).
- **The <user> command:** it is `~/projects/<user>_mind/venv/bin/<user>`, the brain's venv. No
  venv has to be activated. Inside a Claude session, type `!` before the command.

## Prerequisites

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `db7a099` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy of the dashboard (git pull skipped by design): `git branch --show-current` -> develop; `git log -1 --format=%h` -> f572335; `git merge-base --is-ancestor db7a099 HEAD` -> true, so f572335 is later than db7a099.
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
      [agent] For you: the sandbox started its server with `python -m server --port 4405` (log line `<user>_dashboard: http://127.0.0.1:4405/#token=...`), not through bin/<user>-dashboard, so the launcher's `running on ..., press Ctrl-C to stop` line was not seen here. web/dist was not older than any web/src file.
      ```
- [x] **P3. The brain checkout's branch, which decides the memories' scope.** In the terminal you
      keep for this checklist (not the one running the dashboard):
      ```
      git -C ~/projects/<user>_mind branch --show-current
      ```
      Pass: one branch name; write it in this step's Evidence box. On `<user>_dashboard` the new memories get the
      scope `<user>_dashboard`. On `master` or `develop` they are `global`.
      <!-- src: <user>_mind memory_write.py --scope help "Default: the active project (else global)" -->
      Fail: an error. Paste it.
      > Do not switch the brain's branch until E is done: recall (A2, E1, F1) only looks at the
      > memories of the branch's project and global ones.

      **Seen:**
      ```
      [agent] PASS: `git -C $BR branch --show-current` -> <user>_dashboard (sandbox brain copy), so the probes get scope <user>_dashboard.
      ```

---

## A. A throwaway memory, and recall finding it

- [x] **A1. Write the throwaway memory and keep its id.**
      ```
      N=$(~/projects/<user>_mind/venv/bin/<user> memory write --content "Checklist probe for the dashboard archive test: the quokka lantern seven entry is a throwaway memory." --type fact --importance 6 | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "N=$N"
      ```
      Pass: `N=` followed by a number. Write it in this step's Evidence box
      <!-- src: <user>_mind memory_db.add_entry "Memory entry created with ID {entry_id}"; _common.cli_finish "OK " + message -->
      Fail: `N=` with nothing after it. Run the command again without the `N=$(` and `| sed …)`
      parts and paste what it prints.
      > Expected, do not report: lines starting `SUGGEST --path` may print above `N=`. The memory
      > is not filed under the memory tree, which is fine for a throwaway.

      **Seen:**
      ```
      [agent] PASS: `N=$(<user> memory write --content "Checklist probe for the dashboard archive test: the quokka lantern seven entry is a throwaway memory." --type fact --importance 6 | sed ...); echo "N=$N"` -> N=439 (sandbox memory.db).
      ```
- [x] **A2. Recall shows it.** Same terminal:
      ```
      ~/projects/<user>_mind/venv/bin/<user> memory explain "what is the quokka lantern seven entry" | sed -n '/^ADMITTED:/,/^REJECTED/p' | grep -c "#$N "
      ```
      Pass: `1`. The memory is among those recall would put into a Claude session for this prompt.
      This command only replays the decision; it writes nothing.
      <!-- src: <user>_mind memory_recall.py explain() "ADMITTED:" lines, _verdict "#<id> …" -->
      Fail: `0`. Run it again without the `| sed … | grep …` part and paste the `ADMITTED:` block.

      **Seen:**
      ```
      [agent] PASS: `<user> memory explain "what is the quokka lantern seven entry" | sed -n '/^ADMITTED:/,/^REJECTED/p' | grep -c "#439 "` -> 1. ADMITTED block: `#439 kw b=1.00 cov=1.00 c=0.74 @unfiled tier=unsorted  path: unfiled  shared: entry, lantern, quokka, seven`.
      ```

## B. The Memory screen (tab 2)

- [x] **B1. One entry, counted as one.** Open a new browser tab, paste this into its address bar and
      press Enter, then type `quokka` in the `Search` box:
      ```
      http://127.0.0.1:4317/memory
      ```
      Pass:
      - Before you type, the line above the list reads `<many> ENTRIES`.
      - After you type, it reads `1 ENTRY`, and the list shows one row:
        `#<your N>  FACT  REVIEW  imp 6  <the scope from P3>`, with the probe's text. `REVIEW` is a
        yellow badge: the CLI writes with source `session`, and every active entry you did not
        write yourself waits for your review.
      - The address now holds `q=quokka`.
      <!-- src: web/src/screens/MemoryScreen.tsx count line (pages.total === 1 ? "entry" : "entries"), MemoryRow (needs_review Badge "Review"); server/memory_reviewed.py needs_review; <user>_mind memory_write.py --source default 'session' -->
      Fail: `1 ENTRIES`, or no row. Paste the line and the row.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: before typing the count line read `389 ENTRIES`; after typing quokka it read `1 ENTRY` with one row `#439 FACT REVIEW imp 6 <user>_dashboard` and the probe text; URL /memory?q=quokka. The badge colour (yellow) was not judged.
      ```
- [x] **B2. Open it.** Click the row.
      Pass:
      - The top bar reads `READY. LOAD "MEMORY/#<your N>",8,1`.
      - The right side shows a card `#<your N> · FACT` with a green `ACTIVE` badge.
      - Above the text a dashed yellow box reads `Claude saved this in a session. Recall may bring
        it into new <the scope from P3> sessions when a prompt matches it. Is it right?`, with the
        buttons `CORRECT`, `FIX IT` and a red `WRONG`. (For a global scope the words are `new
        sessions in any project`.)
      - Under the text there is a red-outlined `ARCHIVE` button.
      - The address now also holds `id=` and your N.
      <!-- src: web/src/screens/MemoryScreen.tsx MemoryDetailCard label, state Badge "Active", ReviewBox when needs_review, EntryActions Archive button; web/src/screens/memoryReview.tsx ReviewBox, SessionRef ("a session" when none is recorded), MemoryReviewActions; web/src/screens/memoryModel.ts recallLine, sessionsOf -->
      > Leave the box alone in this checklist. Every Archive below is the `ARCHIVE` button under
      > the text, not `WRONG`: `WRONG` also archives, but records its own reason when Reason is
      > empty, so C2's default reason would not show.
      Fail: no `ARCHIVE` button. Paste what the card shows under the text.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: after clicking the row the URL was /memory?q=quokka&id=439; top bar text `READY. LOAD "Memory/#439",8,1` (rendered uppercase); card `#439 · FACT | ACTIVE | Claude saved this in a session. Recall may bring it into new <user>_dashboard sessions when a prompt matches it. Is it right? | CORRECT | FIX IT | WRONG | <probe text> | ARCHIVE`. Colours (green badge, dashed yellow box, red outline) not judged; screenshot .work/DASH-D1-068/evidence/08-2026-10-17_memory-archive-manual-tests/B2.png
      ```

## C. Archive, Undo, and the toast's time

- [x] **C1. The dialog, and Cancel.** Click `ARCHIVE` under the text (not `WRONG` in the box),
      then `Cancel`.
      Pass:
      - The dialog is titled `ARCHIVE MEMORY #<your N>?`. It reads `It stops being recalled into
        Claude's sessions. Nothing is deleted; you can restore it from Archived.`
      - It has a `Reason` field with the grey hint `optional`, and the buttons `Cancel` and a red
        `Archive`.
      - After `Cancel` the card still shows `ACTIVE`.
      <!-- src: web/src/screens/memoryDialogs.tsx ReasonDialog; web/src/screens/memoryModel.ts archiveLine (recall "eligible"); web/src/screens/MemoryScreen.tsx EntryActions title "Archive memory #" -->
      Fail: no dialog, or the card changed after Cancel. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: dialog text `ARCHIVE MEMORY #439? | It stops being recalled into Claude's sessions. Nothing is deleted; you can restore it from Archived. | REASON | CANCEL | ARCHIVE`; the Reason input's placeholder is `optional`. After Cancel the dialog is gone and the card still reads `#439 · FACT | ACTIVE`. Screenshot C1.png.
      ```
- [x] **C2. Archive with no reason: the default reason is recorded.** Click `ARCHIVE` again, leave
      `Reason` empty, and press the red `Archive`. Keep the mouse pointer still on the toast that
      appears at the bottom left, and keep it there.
      Pass:
      - A toast `#<your N> archived` with an underlined `UNDO`.
      - The card now shows a grey `ARCHIVED` badge, the line
        `Archived <today's date> · archived by the user in the dashboard`, and a `RESTORE` button
        instead of `ARCHIVE`.
      - The list on the left reads `0 ENTRIES` and `NO MEMORIES MATCH`.
      <!-- src: web/src/screens/MemoryScreen.tsx archive() toast("#" + entry + " archived", "ok", { label: "Undo" }), retiredLine; server/routes/memory.py RETIRE_REASON "archived by the user in the dashboard" -->
      Fail: a red toast, or the card still `ACTIVE`. Paste the toast.
      > Expected, do not report: the date is today's date in UTC. Late in the evening it can be
      > tomorrow's date.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: Archive with empty Reason, pointer moved onto the toast. Toast `#439 archived` + `UNDO` at bottom left (x=298, y=833). Card: `#439 · FACT | ARCHIVED | ... | Archived 2026-10-18 · archived by the user in the dashboard | RESTORE`. List: `0 ENTRIES` and `NO MEMORIES MATCH` present. Screenshot C2.png.
      ```
- [x] **C3. The toast waits while the pointer is on it, then Undo restores.** Keep the pointer on
      the toast for a slow count of 15, then click `UNDO`.
      Pass:
      - The toast is still there after the count of 15. A toast with an action stays about 8
        seconds and stands still while the pointer is on it.
      - After `UNDO` a toast `#<your N> restored` shows, and the card shows `ACTIVE` and the
        `ARCHIVE` button again.
      <!-- src: web/src/shell/toast.tsx ACTION_TOAST_MS = 8000, StackedToast onMouseEnter pause / onMouseLeave run; MemoryScreen.tsx restore() toast("#" + entry + " restored") -->
      Fail: the toast vanished while the pointer was on it, or `UNDO` left the card `ARCHIVED`.
      Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: with the pointer held on the toast, it was still visible after 15000 ms. After UNDO a `#439 restored` toast showed; the card read `#439 · FACT | ACTIVE` and one ARCHIVE button was back.
      ```
- [x] **C4. Archive with a reason; the toast goes by itself after about 8 seconds.** Click
      `ARCHIVE`, type `checklist test reason` in `Reason`, and press `Archive`. Then move the pointer
      away from the toast and do not touch it. Count slowly.
      Pass:
      - The card's line reads `Archived <today's date> · checklist test reason`.
      - The `#<your N> archived` toast with `UNDO` is still there at a count of 5, and gone by a
        count of about 10.
      <!-- src: web/src/shell/toast.tsx ACTION_TOAST_MS = 8000 (TOAST_MS = 3200 for toasts without an action); server/routes/memory.py retirement() last "retired <date>: <reason>" note -->
      Fail: the toast is gone after about 3 seconds, or the line shows the default reason. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: archived with Reason `checklist test reason`, pointer moved away. Card line `Archived 2026-10-18 · checklist test reason`. Toast visibility sampled each second after the click: 1s-8s up, 9s gone, 10s-12s gone (about 8 s, not 3.2 s).
      ```

## D. The Archived view (tab 2)

- [x] **D1. It is listed there, with its reason and date.** Click the `ARCHIVED` tab at the right of
      the filter bar. The search still holds `quokka`.
      Pass:
      - The address holds `view=archived`.
      - The line above the list reads `1 ARCHIVED ENTRY`.
      - The row for your N has an extra grey line `Archived <today's date> · checklist test reason`.
      <!-- src: web/src/screens/MemoryScreen.tsx count line ("archived " + "entry"), MemoryRow retiredLine; server/routes/memory.py archived_row -->
      Fail: `0 ARCHIVED ENTRIES`, or the row has no `Archived` line. Paste the list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: after clicking ARCHIVED the URL was /memory?q=quokka&id=439&view=archived; count line `1 ARCHIVED ENTRY`; row `#439 FACT imp 6 <user>_dashboard <probe text> 2026-10-18 Archived 2026-10-18 · checklist test reason`.
      ```
- [x] **D2. The archived sorts.** Clear the `Search` box. Your own archived memories are now listed
      too; this only reads them.
      Pass:
      - The `Sort` select reads `Date archived` and the button beside it `NEWEST FIRST`. The
        select's list holds `Date archived`, `Date created`, `Last updated` and `Importance`.
      - Your N is the first row, as the newest archive.
      - **NEWEST FIRST:** pressing it shows `OLDEST FIRST`, adds `dir=asc` to the address, and your
        N moves away from the top. (That holds when you have other archived memories.) Press it
        again for `NEWEST FIRST`.
      - **Date created:** adds `sort=created`. The dates on the rows' bottom lines run newest
        first.
      - **Importance:** the `imp` numbers on the rows run from high to low.
      - Then choose `Date archived` again.
      <!-- src: web/src/screens/MemoryScreen.tsx ARCHIVED_SORTS (Date archived first), MEMORY_SORTS; web/src/screens/sort.tsx SortControls, DirButton; server/routes/memory.py ARCHIVED_SORTS, _sort_key -->
      Fail: `Date archived` is missing, or a sort leaves the order unchanged. Paste the first three
      rows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: search cleared: `14 ARCHIVED ENTRIES` (sandbox data). Sort select reads `Date archived`, options [Date archived, Date created, Last updated, Importance], button `NEWEST FIRST`; first row #439. Pressing it -> `OLDEST FIRST`, URL gained dir=asc, #439 moved to index 13 of 14 (first row #23). Pressed again -> NEWEST FIRST. Date created -> URL sort=created, dates 2026-10-18,2026-10-18,2026-10-09,2026-10-09,2026-10-03,... (descending). Importance -> sort=importance, imp 8,7,7,7,6,6,6,6,6,6,5,5,5,5 (descending). Date archived again -> sort=archived.
      ```
- [x] **D3. The filters work on archived entries.** Type `quokka` in `Search` again.
      1. Click `+ DECISION` in the `TYPE` chips.
      2. Click `+ FACT`.
      3. Remove both chips with their `×`.
      4. Click `+ 7-8` in `IMPORTANCE`.
      5. Remove it, and click `+ 4-6`.

      Pass:
      - After `+ DECISION` the list reads `0 ARCHIVED ENTRIES` and `NO ARCHIVED MEMORIES MATCH`.
      - After `+ FACT`, your N is back (`1 ARCHIVED ENTRY`).
      - After `+ 7-8` the list is empty; after `+ 4-6`, your N is back.
      - Remove the `4-6` chip at the end.
      <!-- src: web/src/screens/MemoryScreen.tsx MEMORY_FILTERS (TYPE_FILTER, IMPORTANCE_FILTER, IMPORTANCE_BANDS), ListState empty "No archived memories" + " match" -->
      Fail: a chip that does not change the list. Name the chip.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405, search quokka in Archived: + DECISION -> `0 ARCHIVED ENTRIES` and `NO ARCHIVED MEMORIES MATCH` (URL type=decision); + FACT -> `1 ARCHIVED ENTRY` (#439); both removed via their x (`Remove Type fact`, `Remove Type decision`) -> 1 entry; + 7-8 -> `0 ARCHIVED ENTRIES`; removed, + 4-6 -> `1 ARCHIVED ENTRY` (#439); 4-6 removed at the end.
      ```
- [x] **D4. Restore from the Archived view.** Click your N's row, then `RESTORE`. The dialog is titled
      `RESTORE MEMORY #<your N>?` and reads `It is active again. Recall may bring it into new
      <the scope from P3> sessions when a prompt matches it.` Leave `Reason` empty and press
      `Restore`.
      Pass:
      - A toast `#<your N> restored`, with no `UNDO`.
      - The card shows `ACTIVE` and the `ARCHIVE` button.
      - The archived list reads `0 ARCHIVED ENTRIES`.
      <!-- src: web/src/screens/memoryModel.ts restoreLine, sessionsOf; server/routes/memory.py recall_state (importance 6 is not below MIN_IMPORTANCE 6: eligible), RESTORE_REASON; web/src/screens/MemoryScreen.tsx restore() toast without action -->
      Fail: a red toast. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: dialog `RESTORE MEMORY #439? | It is active again. Recall may bring it into new <user>_dashboard sessions when a prompt matches it. | REASON | CANCEL | RESTORE`. After Restore with empty Reason: toast `#439 restored | x` (no UNDO); card `#439 · FACT | ACTIVE` with one ARCHIVE button; list `0 ARCHIVED ENTRIES`. Screenshot D4.png.
      ```

## E. A replaced memory: Replaced by

- [x] **E1. Write a second wording that replaces the first, and see recall move to it.** Same
      terminal:
      ```
      M=$(~/projects/<user>_mind/venv/bin/<user> memory write --content "Checklist probe, second wording: the quokka lantern seven entry replaced its first wording." --type fact --importance 6 --supersedes "$N" | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p'); echo "M=$M"; ~/projects/<user>_mind/venv/bin/<user> memory explain "what is the quokka lantern seven entry" | sed -n '/^ADMITTED:/,/^REJECTED/p' | grep -c -e "#$M " -e "#$N "
      ```
      Pass: `M=` followed by a new number, which you write in this step's Evidence box. Then `1`: recall now shows
      the replacement, and not the first wording any more.
      <!-- src: <user>_mind memory_db.supersede_entry "Memory entry created with ID {new_id}, superseding #{old_id}"; memory_recall candidates (active only) -->
      Fail: `M=` with nothing after it, or a count of `2` or `0`. Paste the output. (The first
      wording must be active, as D4 left it; run the write without `M=$(` and `| sed …` to see a
      refusal.)

      **Seen:**
      ```
      [agent] PASS: `M=$(<user> memory write --content "Checklist probe, second wording: ..." --type fact --importance 6 --supersedes "$N" | sed ...)` -> M=440; then the explain | grep -c -e "#440 " -e "#439 " -> 1. ADMITTED: `#440 kw b=1.00 cov=1.00 c=0.77 ...` (439 not admitted).
      ```
- [x] **E2. The first one says to archive its replacement.** In tab 2 click the `ALL ENTRIES` tab
      and search `quokka`. Click the row of your M. In its card under `SUPERSEDES`, click the row of
      your N.
      Pass:
      - N's card shows a yellow `SUPERSEDED` badge, and no `ARCHIVE` or `RESTORE` button.
      - It shows the line `Replaced by #<your M>: archive that one instead`.
      - `SUPERSEDED BY` lists your M.
      <!-- src: web/src/screens/MemoryScreen.tsx EntryActions (superseded_by: offer "archive" when the newest successor is active), state Badge "Superseded", ChainRows -->
      Fail: an `ARCHIVE` or `RESTORE` button on N, or the line says `restore`. Paste the line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: ALL ENTRIES + search quokka -> `1 ENTRY`; #440's card lists SUPERSEDES #439; clicking it opened id=439: `#439 · FACT | SUPERSEDED | ... | Replaced by #440: archive that one instead | ... | SUPERSEDED BY | #440`. ARCHIVE/RESTORE buttons on the card: 0. Badge colour not judged. Screenshot E2.png.
      ```
- [x] **E3. Archive the replacement: this is the cleanup.** Click your M in `SUPERSEDED BY`, press
      `ARCHIVE` under the text (M's card also has the review box; not `WRONG`), type `checklist cleanup` in `Reason`, and press `Archive`.
      Pass: a toast `#<your M> archived`, and M's card reads
      `Archived <today's date> · checklist cleanup`. Do not press `UNDO`.
      <!-- src: web/src/screens/MemoryScreen.tsx archive(), retiredLine -->
      Fail: a red toast. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: clicked #440 in SUPERSEDED BY (URL id=440), ARCHIVE under the text, Reason `checklist cleanup`, Archive: toast `#440 archived` present; card `#440 · FACT | ARCHIVED | ... | Archived 2026-10-18 · checklist cleanup | RESTORE`. UNDO not pressed.
      ```
- [x] **E4. Now the first one says to restore its replacement.** Press the browser's Back button
      once.
      Pass: N's card is back, and its line now reads
      `Replaced by #<your M>: restore that one instead`.
      <!-- src: web/src/screens/MemoryScreen.tsx EntryActions (offer "restore" when the newest successor is not active, DASH-D1-012 F2) -->
      Fail: it still says `archive that one instead` after a reload (F5). Paste the line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: browser Back -> URL id=439; card line `Replaced by #440: restore that one instead`; same line after a reload.
      ```

## F. Recall no longer shows them, and nothing was deleted

- [x] **F1. Recall shows neither.** Same terminal:
      ```
      ~/projects/<user>_mind/venv/bin/<user> memory explain "what is the quokka lantern seven entry" | sed -n '/^ADMITTED:/,/^REJECTED/p' | grep -c -e "#$M " -e "#$N "
      ```
      Pass: `0`. In E1 the same command printed `1`. Archived and replaced memories are not
      candidates for recall.
      <!-- src: <user>_mind memory_recall candidates() (active entries only) -->
      Fail: `1`. Run it without the `| sed … | grep …` part and paste the `ADMITTED:` block.

      **Seen:**
      ```
      [agent] PASS: `<user> memory explain "what is the quokka lantern seven entry" | sed -n '/^ADMITTED:/,/^REJECTED/p' | grep -c -e "#440 " -e "#439 "` -> 0 (E1 printed 1).
      ```
- [x] **F2. Nothing is left in the Archived view to clean up but the cleanup itself.** In tab 2
      click `ARCHIVED` and search `quokka`.
      Pass: `1 ARCHIVED ENTRY`: your M with `Archived <today's date> · checklist cleanup`. Your N is
      not listed: a replaced memory is not an archived one, since its replacement is the current
      truth.
      <!-- src: server/routes/memory.py is_archived (inactive with no successor) -->
      Fail: two rows, or none. Paste the list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: ARCHIVED + search quokka -> `1 ARCHIVED ENTRY`: `#440 FACT imp 6 <user>_dashboard <second wording> 2026-10-18 Archived 2026-10-18 · checklist cleanup`; #439 not listed.
      ```
- [x] **F3. Both rows are still in memory.db, inactive.** Same terminal:
      ```
      ~/projects/<user>_mind/venv/bin/<user> memory read --id "$M" | grep -e '^#' -e '^  context:'; ~/projects/<user>_mind/venv/bin/<user> memory read --id "$N" | head -1
      ```
      Pass, three lines:
      - `#<your M> [fact, importance 6, scope <the scope>, authored <date>, retired]`;
      - a `  context:` line ending in `retired <date>: checklist cleanup`;
      - `#<your N> [fact, importance 6, scope <the scope>, authored <date>, retired]`.
      <!-- src: <user>_mind memory_read.py _entry_line ("active" if is_active else "retired"), describe_entry context line -->
      Fail: `ERROR …` (the row is gone), or `active` on either. Paste the output.
      > Expected, do not report: nothing is ever deleted. Both throwaway memories stay in memory.db
      > as inactive rows, which recall and the Active view skip.

      **Seen:**
      ```
      [agent] PASS: `<user> memory read --id 440 | grep -e '^#' -e '^  context:'; <user> memory read --id 439 | head -1` ->
      #440 [fact, importance 6, scope <user>_dashboard, authored 2026-10-18, retired]
        context: supersedes #439; retired 2026-10-18: checklist cleanup
      #439 [fact, importance 6, scope <user>_dashboard, authored 2026-10-18, retired]
      ```

When everything is marked, press `SEND BACK` in tab 1, and close tab 2.

---

## Known limits

- The reviewer's three findings on this ticket (the 3.2 s toast, the `Replaced by` wording when the
  successor is archived, and `1 entries`) were fixed in the slice 2 branch review. C3, C4, E4 and B1
  walk those fixes.
- An archived memory that was closed without a `retired <date>:` note (from an older tool) is
  listed with `Archived — · no reason recorded`. This is not walked; tests cover it.
- A refused archive or restore (409: the memory changed meanwhile, from the CLI or another tab)
  shows a red toast and reloads the list and card. This is not walked; tests cover it.
- Recall is checked with `<user> memory explain`, which replays recall's decision for a prompt.
  This checklist does not start a Claude session to watch the hook inject the memory.
- The Undo toast's 8 seconds are counted by hand here; tests check the timer.
- The two throwaway memories stay in memory.db as inactive rows (F3). The brain never deletes a
  memory. `<user> memory restore` could bring the second one back, but nothing here asks you to.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the dashboard's branch and commit; writes nothing |
| `<user>-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `<user>-dashboard` terminal | P2: stops the running server |
| `git -C ~/projects/<user>_mind branch --show-current` | P3: shows the brain's branch, which sets the new memories' scope; writes nothing |
| `N=$(…/<user> memory write --content "…" --type fact --importance 6 \| sed …)` | A1: writes the throwaway memory to memory.db (and the brain's daily log) and keeps its id in `$N` |
| `…/<user> memory explain "…" \| sed … \| grep -c …` | A2, E1, F1: replays recall for one prompt and counts the throwaway ids among ADMITTED; read only, no model call |
| `M=$(…/<user> memory write … --supersedes "$N" \| sed …)` | E1: writes the second wording, which closes `$N` as replaced, and keeps its id in `$M` |
| `…/<user> memory read --id "$M"` / `"$N"` | F3: shows one memory with its state and context; read only |

No step spends money and nothing is pushed. The writes are the two throwaway memories (A1, E1) and
their archive and restore through the Memory screen (C, D, E). Nothing else in memory.db changes.
