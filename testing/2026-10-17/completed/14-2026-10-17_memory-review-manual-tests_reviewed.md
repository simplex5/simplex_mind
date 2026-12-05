# Memory review: Needs review and New memory, manual tests (DASH-D1-034)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `14-2026-10-17_memory-review-manual-tests_reviewed.md`. Ticket DASH-D1-034 closes only on your marks.

This checklist covers Memory's **Needs review** tab and the **New memory** dialog:
- the Needs review list: what it holds, its chips, sort and search, in the address;
- the dashed warn box, and the three things it says about recall, on three of your real memories;
- Correct (and its Undo), Fix it (a correction that replaces the entry), Wrong (archive);
- the Archive and Restore dialogs' lines, which follow the same three recall states;
- the New memory dialog: the scopes it offers, its importance taken from recall's floor, and a
  duplicate refusal;
- distiller candidates: what can and cannot be checked today.

**What this changes. Read this before you start.**
- **Five throwaway memories.** Section B writes four with `<user> memory write`, section F one more
  in the dialog. Every one starts `Checklist probe` and is scoped to `<user>_dashboard`. Section H
  archives all of them (and the entry Fix it writes). Nothing is deleted.
- **Your own memories are only read.** Section C opens three of them (#1, #88, #143) and changes
  nothing: do not press Correct, Fix it or Wrong on them.
- **The reviewed list.** Correct writes one id into `~/projects/<user>_dashboard/data/memory-reviewed.json`
  (the dashboard's own list of checked entries, ids only). D1's id stays there; it names an entry
  that section H archives.
- **This checklist's marks** are saved as always.

**Verified against:** 3f484d2c16cbcd6e1667de0a170d81a11ee4be7c
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Covers:** server/memory_reviewed.py, web/src/screens/filters.tsx, server/routes/memory_review.py, server/routes/memory.py, server/routes/common.py, web/src/screens/MemoryScreen.tsx, web/src/screens/memoryReview.tsx, web/src/screens/memoryDialogs.tsx, web/src/screens/memoryModel.ts, web/src/notes/model.ts
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.
**Corrected:** re-stamped against e7c3eb9, the slice 3 branch fix (DASH-D1-048). New memory and Fix
it now write only scopes recall reads: `<user>_mind` (the brain itself) is written global. F1 now
opens New memory from the list's `<user>_mind` scope and checks the dialog's scopes. The New
memory hint now says recall may bring entries in, so F1 quotes it and its known-limit callout is
gone. The expiry part of DASH-D1-034 F4 is an accepted limit: Known limits quotes it. Earlier:
re-stamped against 2302e49, which makes Needs review's Scope chips keep a project's case: the A2 known limit is now step A3, and the line is gone from Known limits.

**Numbers in this file are from 2026-10-17.** Counts (361 entries to review) are from your
memory.db on 2026-10-17; they grow with every memory Claude writes.

**Run this checklist once.** The commands find the throwaway entries by their text. A second run
would write the same texts again and be refused as duplicates of the first run's archived entries.

**Tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the dashboard pages. Open a second tab on the same address.
- "The address" means tab 2's address bar.
- The dashboard shows labels, buttons, chips and badges in capitals. The Pass lines quote them as
  you see them.

## Prerequisites

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `e7c3eb9` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped by design): branch develop, `git log -1 --format=%h` -> f572335; `git merge-base --is-ancestor e7c3eb9 HEAD` -> true, so later than e7c3eb9.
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
      [agent] For you: the sandbox started its server with `python -m server --port 4405`, not bin/<user>-dashboard, so the launcher's `running on ...` line was not seen. web/dist was not older than any web/src file.
      ```
- [x] **P3. The terminal tools, and recall's two limits as the brain has them.** In a second
      terminal:
      ```
      sqlite3 --version | cut -c1-6; grep -nE "^(MIN_IMPORTANCE|EVENT_MAX_AGE_DAYS) =" ~/projects/<user>_mind/src/utils/agent_skills/memory/memory_recall.py | cut -c1-30
      ```
      Pass: a version such as `3.45.1`, then `62:MIN_IMPORTANCE = 6` and
      `63:EVENT_MAX_AGE_DAYS = 14` (the start of each line). The steps below quote 6 and 14; if the
      brain's numbers differ, the page follows the brain's, and the quotes should be read with them.
      <!-- src: <user>_mind memory_recall.py MIN_IMPORTANCE, EVENT_MAX_AGE_DAYS; server/routes/memory.py recall_limits (read from the brain module) -->
      Fail: `command not found`, or no lines. Paste the output.

      **Seen:**
      ```
      [agent] PASS: `sqlite3 --version | cut -c1-6` -> 3.50.6; grep on the sandbox brain's memory_recall.py ->
      62:MIN_IMPORTANCE = 6
      63:EVENT_MAX_AGE_DAYS = 14
      ```

---

## A. The Needs review list (tab 2)

- [x] **A1. Needs review holds what Claude and the tools wrote.** Click `Memory` in the SideNav,
      then the `Needs review` tab.
      Pass:
      - The address holds `view=review`. The tab reads `Needs review` with a number, and the list
        starts `<the same number> TO REVIEW` (361 on 2026-10-17: every active entry, since none of
        yours was written by you in the dashboard yet).
      - Each row reads `#<id>`, a type badge, an orange `REVIEW` badge, `imp <n>` and the scope, then
        two lines of the text and the date it was written. The newest is on top.
      - The middle reads `SELECT AN ENTRY`.
      <!-- src: server/routes/memory_review.py review_list (active, source not 'user', not in data/memory-reviewed.json; newest written first); server/memory_reviewed.py needs_review; web/src/screens/memoryReview.tsx ReviewRow; MemoryScreen.tsx Tabs ("Needs review", count items.length), rows.length + " to review" -->
      Fail: an empty list, or an error card. Paste it.
      > Expected, do not report: a memory you write yourself (the New memory dialog, or a note's
      > Save to memory) is never listed here. Only entries whose source is not `user` need review.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: Memory > Needs review: URL /memory?view=review; tab `NEEDS REVIEW 388`; list `388 TO REVIEW` (sandbox copy of today's data, 361 on 10-17); top row `#438 PREFERENCE REVIEW imp 8 global <text>` with rows newest first (#438, #437, #436); `SELECT AN ENTRY` shown. Badge colour not judged. Screenshot .work/DASH-D1-068/evidence/14-2026-10-17_memory-review-manual-tests/A1.png
      ```
- [ ] **A2. Chips, sort and search, under `r.` in the address.** Under the toolbar:
      Pass:
      - The chips are `SOURCE` (`+ MEMORY · <n>`, `+ DISTILLER CANDIDATE · 0`), `TYPE`, `SCOPE`,
        `IMPORTANCE` (`+ 1-3`, `+ 4-6`, `+ 7-8`, `+ 9-10`) and `DATE WRITTEN` (`+ TODAY`,
        `+ LAST 7 DAYS`, `+ LAST 30 DAYS`, `+ OLDER`), each with a count.
      - Click `+ EVENT` in `TYPE`: the address holds `r.type=event`, every row has an `EVENT` badge,
        and `<n> TO REVIEW` equals that chip's count. Remove the tag.
      - Pick `Importance` in the `Sort` select: the address holds `r.sort=importance`, the button
        reads `MOST FIRST`, and the `imp` figures fall from the top. Pick `Date written` again.
      - Type `force-pushed` in `Search`: after a moment the address holds `q=force-pushed`, and the
        list is the one row `#143`. Clear the box.
      - Click `+ 9-10` in `IMPORTANCE` and press F5: after the reload the address still holds
        `view=review` and `r.imp=9-10`, and the tag is still set. Remove it.
      <!-- src: web/src/screens/memoryReview.tsx reviewFilters (REVIEW_PREFIX "r.": source, type, scope, imp, written), REVIEW_SORTS (written, importance "Most first"), reviewRows (q, case-blind) -->
      Fail: a chip that does not narrow the list, or keys without `r.`. Paste the address.

      **Seen:**
      ```
      [agent] FAIL (CHECKLIST STALE): everything matched except the search. Searching `force-pushed` gives two rows, `#143` and `#132`, not the single row `#143` the step expects. Memory #132 (a decision written 2026-07-16, active, source session) has `force-pushed` at character 290 of its text, so the one-row claim was likely never true; the app's case-blind search is right. The rest matched: chips SOURCE (`+ MEMORY · 388`, `+ DISTILLER CANDIDATE · 0`), TYPE, SCOPE, IMPORTANCE (`+ 1-3 · 0` .. `+ 9-10 · 20`) and DATE WRITTEN (`+ TODAY · 14`, `+ LAST 7 DAYS · 199`, `+ LAST 30 DAYS · 254`, `+ OLDER · 134`); + EVENT -> r.type=event, `23 TO REVIEW` = chip count 23, all 23 rows EVENT; Sort Importance -> r.sort=importance, button `MOST FIRST`, imp 10,9,9,9...; the search URL held q=force-pushed; + 9-10 then reload -> URL still view=review&r.imp=9-10 and the tag still set.
      ```
- [x] **A3. The Scope chips keep a project's case; global stays in capitals.** Look at the `SCOPE`
      chips.
      Pass:
      - The project scopes read in lowercase, as registered (`+ <user>_dashboard · <n>`,
        `+ app_test2 · <n>`).
      - `+ GLOBAL · <n>` stays in capitals, like the labels `SOURCE`, `TYPE`, `SCOPE` and the other
        chips (`+ MEMORY`, `+ EVENT`).
      - Click `+ <user>_dashboard`: the address holds `r.scope=<user>_dashboard`, and every row's
        scope reads `<user>_dashboard`. Remove the tag.
      <!-- src: web/src/screens/memoryReview.tsx reviewFilters (scope: global plain, a project scope ownCase: true); web/src/screens/filters.tsx FilterRow shown (ownCase -> keepOwnCase) -->
      Fail: `+ SIMPLEX_DASHBOARD` in capitals (the page before 2302e49), or `global` in lowercase.
      Paste the chips.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: Scope chips rendered `+ GLOBAL · 188`, `+ app_test2 · 137`, `+ comfyui · 2`, `+ <user>_dashboard · 61`. + <user>_dashboard -> URL r.scope=<user>_dashboard, 61 rows, every one scoped <user>_dashboard. Screenshot A3.png.
      ```

## B. The throwaway entries (terminal)

- [x] **B1. Write four throwaway memories.** In the second terminal, run the four lines:
      ```
      cd ~/projects/<user>_mind && venv/bin/<user> memory write --content "Checklist probe heron bucket: the dashboard review step marks this throwaway entry as correct." --type fact --importance 5 --scope <user>_dashboard 2>/dev/null | head -1
      cd ~/projects/<user>_mind && venv/bin/<user> memory write --content "Checklist probe otter ladder: a throwaway fact that Fix it rewrites in the dashboard." --type fact --importance 5 --scope <user>_dashboard 2>/dev/null | head -1
      cd ~/projects/<user>_mind && venv/bin/<user> memory write --content "Checklist probe lynx paddle: a throwaway entry the Wrong button archives from Needs review." --type fact --importance 6 --scope <user>_dashboard 2>/dev/null | head -1
      cd ~/projects/<user>_mind && venv/bin/<user> memory write --content "Checklist probe kestrel lantern: a throwaway event dated 2026-09-01 so recall treats it as old." --type event --importance 6 --authored 2026-09-01 --scope <user>_dashboard 2>/dev/null | head -1
      ```
      Type the four numbers in this step's Evidence box, as `heron n, otter n, lynx n, kestrel n`.
      Pass: four lines `OK Memory entry created with ID <n>`, the numbers rising.
      <!-- src: <user>_mind memory_write.py main (write_to_memory, source default 'session'), _common.py cli_finish ("OK " + message); memory_db.py add_entry ("Memory entry created with ID ") -->
      Fail: an `ERROR` line. Paste it.
      > Expected, do not report: the lynx entry is at importance 6, so until section H archives it,
      > recall may bring it into a <user>_dashboard session whose prompt mentions a lynx paddle. The
      > other three are below the floor or an old event.

      **Seen:**
      ```
      [agent] PASS: the four writes run with the sandbox <user> ->
      OK Memory entry created with ID 441
      OK Memory entry created with ID 442
      OK Memory entry created with ID 443
      OK Memory entry created with ID 444
      heron 441, otter 442, lynx 443, kestrel 444.
      ```
- [x] **B2. They are in Needs review.** In tab 2, type `Checklist probe` in `Search`.
      Pass: four rows, the four numbers of B1, each with a `REVIEW` badge, `imp 5` or `imp 6`, and
      `<user>_dashboard`. The tab's count is 4 more than in A1.
      <!-- src: server/memory_reviewed.py needs_review (source 'session' is not 'user') -->
      Fail: fewer rows. Paste the list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: Needs review, search `Checklist probe` -> `4 TO REVIEW`: #444 EVENT REVIEW imp 6 <user>_dashboard, #443 FACT REVIEW imp 6, #442 FACT REVIEW imp 5, #441 FACT REVIEW imp 5 (all <user>_dashboard). Tab `NEEDS REVIEW 392` = 388 + 4.
      ```

## C. The warn box on three of your own memories (tab 2, read only)

Do not press `CORRECT`, `FIX IT` or `WRONG` in this section.

- [x] **C1. An entry recall may bring in: #88.** Type `protocols unified across` in `Search` and click
      the one row, `#88`.
      Pass:
      - The card is labelled `#88 · DECISION` with a green `ACTIVE` badge.
      - Above the text, a dashed orange box reads `Claude saved this in a session. Recall may bring it
        into new sessions in any project when a prompt matches it. Is it right?`, with `CORRECT`,
        `FIX IT` and a red `WRONG`.
      <!-- src: web/src/screens/memoryReview.tsx ReviewBox ("Claude saved this in " + SessionRef "a session" + recallLine + " Is it right?"); web/src/screens/memoryModel.ts recallLine (eligible), sessionsOf ("new sessions in any project" for global); server/routes/memory.py recall_state (importance 9 >= 6, not an event: eligible) -->
      Fail: no box, or another recall sentence. Paste the box.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: `#88 · DECISION | ACTIVE | Claude saved this in a session. Recall may bring it into new sessions in any project when a prompt matches it. Is it right? | CORRECT | FIX IT | WRONG`. Nothing pressed. Colours not judged.
      ```
- [x] **C2. An entry below the floor: #1.** Search `Memory system operational` and click `#1`.
      Pass: the box reads `Claude saved this in a session. Recall does not bring it in on its own at
      importance 5 (the floor is 6); it stays searchable. Is it right?`
      <!-- src: web/src/screens/memoryModel.ts recallClaim (below_importance), recallLine ("; it stays searchable."); server/routes/memory.py recall_state (5 < MIN_IMPORTANCE) -->
      Fail: it says recall may bring it in. Paste the box.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: `#1 · FACT | ACTIVE | Claude saved this in a session. Recall does not bring it in on its own at importance 5 (the floor is 6); it stays searchable. Is it right?`
      ```
- [x] **C3. An old event: #143.** Search `force-pushed` and click `#143`.
      Pass: the card is labelled `#143 · EVENT`, and the box reads `Claude saved this in a session.
      Recall stops showing events after 14 days, and this one is older; it stays searchable. Is it
      right?`
      <!-- src: web/src/screens/memoryModel.ts recallClaim (old_event); server/routes/memory.py recall_state (event decided 2026-08-09, older than EVENT_MAX_AGE_DAYS) -->
      Fail: it says recall may bring it in. Paste the box.
      > When you have read it: clear the search box, and press the browser's Back until no entry is
      > open.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: `#143 · EVENT | ACTIVE | Claude saved this in a session. Recall stops showing events after 14 days, and this one is older; it stays searchable. Is it right?` Screenshot C3.png.
      ```

## D. Correct, Fix it, Wrong (tab 2, then the terminal)

- [x] **D1. Correct takes the entry off the list; Undo puts it back.** Search `Checklist probe`, open
      the heron row, and press `CORRECT`.
      Pass:
      - The box's line ended `… importance 5 (the floor is 6); it stays searchable. Is it right?`
        before the click.
      - After it, a toast `#<heron> marked correct` with `UNDO`. The box is gone from the card, and the
        heron row leaves the list (3 rows).
      - Click `UNDO` within 8 seconds: a toast `#<heron> back in Needs review`, and the row and the
        box are back.
      - Press `CORRECT` again and let the toast go.
      <!-- src: web/src/screens/MemoryScreen.tsx correct (POST /api/memory/<id>/reviewed, toast "marked correct" with Undo), unmark (DELETE, "back in Needs review"); server/routes/memory_review.py mark_reviewed, unmark_reviewed -->
      Fail: the row stays after Correct, or Undo does nothing. Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: heron #441 box before: `... importance 5 (the floor is 6); it stays searchable. Is it right?`. CORRECT -> toast `#441 marked correct` + UNDO; box gone from card; list `3 TO REVIEW` (#444, #443, #442). UNDO -> toast `#441 back in Needs review`, box and row back (`4 TO REVIEW`). CORRECT again, toast left to expire -> `3 TO REVIEW`.
      ```
- [x] **D2. Correct writes only the reviewed list.** In the second terminal:
      ```
      cat ~/projects/<user>_dashboard/data/memory-reviewed.json; sqlite3 "file:$HOME/projects/<user>_mind/database/memory/memory.db?mode=ro" "SELECT id, is_active, source FROM memory_entries WHERE content LIKE 'Checklist probe heron%'"
      ```
      Pass: a list in square brackets holding your heron number (only that one, if you never pressed
      Correct before), then `<heron>|1|session`: the memory itself is unchanged.
      <!-- src: server/memory_reviewed.py (data/memory-reviewed.json, a JSON array of ids, sorted) -->
      Fail: `No such file or directory`, or the entry is changed. Paste the output.

      **Seen:**
      ```
      [agent] PASS: data/memory-reviewed.json did not exist before D1. After it: `cat $DS/data/memory-reviewed.json; sqlite3 "file:$BR/database/memory/memory.db?mode=ro" "SELECT id, is_active, source ... heron%"` ->
      [441]
      441|1|session
      ```
- [ ] **D3. Fix it writes a correction that replaces the entry.** In tab 2, open the otter row and
      press `FIX IT`.
      Pass:
      - The box gives way to an editor holding the entry's text, `SAVE CORRECTION` greyed and
        `CANCEL`.
      - Change the text to `Checklist probe otter ladder: a throwaway fact that Fix it rewrote,
        corrected in the dashboard.` (`SAVE CORRECTION` lights up), and press it.
      - A toast `#<otter> corrected: now #<a new number>`, and the new entry opens: write its number
        in this step's Evidence box. It has no warn box (you wrote it), and under the tree a `SUPERSEDES` row names
        `#<otter>`.
      - Click that `#<otter>` row: the card reads `SUPERSEDED`, and in place of an Archive button
        `Replaced by #<new>: archive that one instead`.
      - The otter row is gone from Needs review.
      <!-- src: web/src/screens/memoryReview.tsx FixEditor ("Save correction" off until changed); MemoryScreen.tsx fix (toast "#" + entry + " corrected: now #" + res.entry.id, opens it), EntryActions (superseded: "Replaced by #" + head + ": " + offer + " that one instead"), ChainRows "Supersedes"; server/routes/memory_review.py correct_memory (write_to_memory supersedes, source 'user', the old scope, type and importance) -->
      Fail: a red line under the editor (paste it), or the old entry is still active.

      **Seen:**
      ```
      [agent] FAIL (CHECKLIST STALE): the step says SAVE CORRECTION is greyed until the text changes. Since 151260f (DASH-D1-051/062, R-D45) the button is enabled with a required star. Pressing it on unchanged text sends nothing and shows `REQUIRED: CHANGE THE TEXT` under the box, focus on Correction (checked on kestrel #444, then Cancel). The rest matched: the editor held the otter text, with CANCEL; after the edit and save, toast `#442 corrected: now #445`, URL id=445; #445 card: source user, no warn box, `SUPERSEDES | #442`; #442's card `SUPERSEDED | ... | Replaced by #445: archive that one instead`, no Archive/Restore button; Needs review then listed only #444, #443. New number: 445. Screenshot D3-editor.png.
      ```
- [x] **D4. Wrong archives the entry, with its own reason.** In the list on the left (still
      searching `Checklist probe`), open the lynx row and press `WRONG`.
      Pass:
      - A dialog `ARCHIVE MEMORY #<lynx>?` reads `It stops being recalled into Claude's sessions.
        Nothing is deleted; you can restore it from Archived.`, with an optional `Reason`.
      - Leave `Reason` empty and press the red `ARCHIVE`: a toast `#<lynx> archived` with `UNDO` (do
        not click it).
      - The card now reads `ARCHIVED`, the line `Archived <today's date> · marked wrong in Needs
        review`, and a `RESTORE` button. The lynx row is gone from Needs review.
      <!-- src: web/src/screens/MemoryScreen.tsx MemoryDetailCard (Wrong -> ReasonDialog, reason || WRONG_REASON), retiredLine; web/src/screens/memoryReview.tsx WRONG_REASON "marked wrong in Needs review"; memoryModel.ts archiveLine (eligible) -->
      Fail: the dialog says recall already leaves it out, or another reason is recorded. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: WRONG on lynx #443 -> dialog `ARCHIVE MEMORY #443? | It stops being recalled into Claude's sessions. Nothing is deleted; you can restore it from Archived. | REASON (placeholder optional) | CANCEL | ARCHIVE`. Empty reason, ARCHIVE -> toast `#443 archived` + UNDO (not clicked); card `ARCHIVED | ... | Archived 2026-10-18 · marked wrong in Needs review | RESTORE`; Needs review list now #444 only.
      ```

## E. The Archive and Restore lines follow the entry (tab 2)

- [x] **E1. Archive lines for an old event and an entry below the floor.** Open the kestrel row (in
      Needs review, search `Checklist probe`), and press `ARCHIVE` (the button under the text, not
      `WRONG`). Read the dialog, type `checklist test` in `Reason` and press `ARCHIVE`. Then do the
      same for heron: click `All entries`, search `heron`, open it and press `ARCHIVE`.
      Pass:
      - Kestrel's dialog reads `Recall already leaves it out, as an event older than 14 days;
        archiving takes it off the active list. Nothing is deleted; you can restore it from
        Archived.`
      - Heron's reads `Recall already leaves it out at importance 5 (the floor is 6); archiving takes
        it off the active list. Nothing is deleted; you can restore it from Archived.`
      - Each ends with a toast `#<n> archived`.
      <!-- src: web/src/screens/memoryModel.ts archiveLine (old_event, below_importance); MemoryScreen.tsx EntryActions (Archive, ReasonDialog) -->
      Fail: either dialog says it stops being recalled. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: kestrel #444 Archive dialog: `Recall already leaves it out, as an event older than 14 days; archiving takes it off the active list. Nothing is deleted; you can restore it from Archived.`; reason `checklist test`; toast `#444 archived`. Heron #441 (All entries, search heron): `Recall already leaves it out at importance 5 (the floor is 6); archiving takes it off the active list. Nothing is deleted; you can restore it from Archived.`; toast `#441 archived`.
      ```
- [x] **E2. The three Restore lines.** Click the `Archived` tab and search `Checklist probe`. Open
      each of lynx, kestrel and heron in turn and press `RESTORE`, read the dialog, then press its
      `RESTORE`. (If you ran checklist 13, its archived walrus entry is listed too: leave it.)
      Pass:
      - Lynx: `It is active again. Recall may bring it into new <user>_dashboard sessions when a prompt
        matches it.`
      - Kestrel: `It is active and searchable again. Recall stops showing events after 14 days, and
        this one is older.`
      - Heron: `It is active and searchable again. Recall does not bring it in on its own at importance
        5 (the floor is 6).`
      - Each ends with a toast `#<n> restored`. In Needs review, lynx and kestrel are back; heron is
        not (it is still on the reviewed list from D1).
      <!-- src: web/src/screens/memoryModel.ts restoreLine (eligible: "It is active again. ", else "It is active and searchable again. ", + recallClaim), sessionsOf ("new " + scope + " sessions"); MemoryScreen.tsx restore toast -->
      Fail: a line that does not match its entry. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: Archived + `Checklist probe` listed #441, #444, #443 and #440 (an inactive probe left by checklist 08 in this sandbox; left alone). Restore dialogs: lynx #443 `It is active again. Recall may bring it into new <user>_dashboard sessions when a prompt matches it.`; kestrel #444 `It is active and searchable again. Recall stops showing events after 14 days, and this one is older.`; heron #441 `It is active and searchable again. Recall does not bring it in on its own at importance 5 (the floor is 6).` Toasts `#443 restored`, `#444 restored`, `#441 restored`. Needs review then: #444, #443 (heron not listed).
      ```

## F. New memory (tab 2)

- [x] **F1. The dialog offers only scopes recall reads, and starts at recall's floor.** Click
      `All entries`, and in the toolbar's `Scope` select choose `<user>_mind`: the address holds
      `scope=<user>_mind`. Press `NEW MEMORY` in the top bar.
      Pass:
      - A dialog `NEW MEMORY` with seven `TYPE` radios, one per memory type, `fact` chosen;
        `Importance` at `6`; the line `Recall may bring in entries of 6 or more by itself.`, and a
        `MEMORY` box reading `What should Claude remember?`. `WRITE ENTRY` is greyed while the box
        is empty.
      - `Scope` reads `global`, although the list is on `<user>_mind`: the brain's own memories are
        written global, because recall never reads a scope named `<user>_mind`.
      - Open the dialog's `Scope` select and read it: `global` first, then your other projects by
        name (`app_test2`, …, `<user>_dashboard`, …), and no `<user>_mind`. Leave it on `global`.
      - Press `CANCEL`. In the toolbar's `Scope` select choose `All scopes` (the address loses
        `scope=`), and press `NEW MEMORY` again: `Scope` reads `global`. Keep this dialog open for
        F2.
      <!-- src: web/src/screens/MemoryScreen.tsx writeScopes (unique ["global", ...projectNames.map(memoryScope)]), NewMemoryDialog defaultScope (memoryScope of the list's scope, else global), the toolbar Scope select (All scopes, global, the projects); web/src/notes/model.ts memoryScope; web/src/screens/memoryDialogs.tsx NewMemoryDialog (type "fact", importance = floor from review.data.recall_limits.min_importance, importanceHint, placeholder, "Write entry" disabled while blank); web/src/screens/memoryModel.ts importanceHint ("Recall may bring in entries of " + floor + " or more by itself."); server/routes/memory_review.py new_memory (scope = memory_scope(scope)), review_list recall_limits; server/routes/common.py memory_scope -->
      Fail: `Scope` reads `<user>_mind`, the select offers `<user>_mind`, or the hint reads
      `Recall brings in entries …` (the page before the slice 3 branch fix). Or Importance at
      another number than P3's floor. Paste the dialog.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: toolbar Scope <user>_mind -> URL scope=<user>_mind. NEW MEMORY dialog: 7 TYPE radios (fact checked), Importance select `6`, hint `Recall may bring in entries of 6 or more by itself.`, MEMORY textarea placeholder `What should Claude remember?`, WRITE ENTRY disabled while empty. Scope select value `global`; options global, app_test2, ..., <user>_dashboard (20 total; no <user>_mind). Cancel, toolbar All scopes -> URL /memory (no scope=), NEW MEMORY again -> Scope `global`. Screenshot F1.png.
      ```
- [x] **F2. Write an entry with an explicit scope.** Choose `<user>_dashboard` in `Scope` and `5` in
      `Importance` (below the floor, so recall leaves it out), and type:
      ```
      Checklist probe badger compass: a throwaway memory written through the New memory dialog.
      ```
      Press `WRITE ENTRY`. Write the number from the toast in this step's Evidence box
      Pass:
      - A toast `#<n> written to memory`, the dialog closes, and the new entry opens: scope
        `<user>_dashboard`, source `user`, importance `5`, and no warn box.
      <!-- src: web/src/screens/MemoryScreen.tsx wroteEntry (toast "#" + id + " written to memory", openEntry); server/routes/memory_review.py new_memory (write_to_memory source 'user', the scope given) -->
      Fail: a red line in the dialog, or another scope. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: scope <user>_dashboard, importance 5, badger text, WRITE ENTRY -> toast `#446 written to memory`, dialog closed, URL id=446; card `#446 · FACT | ACTIVE | ... | ARCHIVE | IMPORTANCE 5 | SCOPE <user>_dashboard | SOURCE user`, no warn box. Number: 446.
      ```
- [x] **F3. The same text again is refused.** Press `NEW MEMORY` again, choose `<user>_dashboard`
      in `Scope`, paste the F2 text, and press `WRITE ENTRY`.
      Pass: the dialog stays open with your text, and a red line under it starts `Refused:
      near-duplicate of #<the F2 number> (100% of this entry's words are already in it, scope
      <user>_dashboard):`, and ends `if both should exist, rerun with --allow-duplicate.` Press
      `CANCEL`.
      <!-- src: web/src/screens/memoryDialogs.tsx NewMemoryDialog (Refusal, the dialog kept open); server/routes/memory_review.py written_entry (409 with the brain's error); <user>_mind memory_write.py check_duplicate -->
      Fail: a second entry is written (a toast `… written to memory`). Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: the same text again in <user>_dashboard -> dialog stays open with the text kept; red line `Refused: near-duplicate of #446 (100% of this entry's words are already in it, scope <user>_dashboard): "Checklist probe badger compass: ..." — if this replaces it, rerun with --supersedes 446; if both should exist, rerun with --allow-duplicate.`; no `written to memory` toast; sqlite shows one badger row only. Screenshot F3.png.
      ```

## G. Distiller candidates

- [x] **G1. No pending candidate on this machine, so Approve and Reject are not tried.** In the second
      terminal:
      ```
      ls ~/projects/<user>_mind/database/memory/distiller_state.json 2>&1 | tail -1
      ```
      Pass: `ls: cannot access '/home/<user>/projects/<user>_mind/database/memory/distiller_state.json': No such file or directory`, as on 2026-10-17, and in tab 2 the `SOURCE` chip reads
      `+ DISTILLER CANDIDATE · 0`. There is nothing to approve or reject.
      <!-- src: <user>_mind distiller.py STATE_PATH, load_state (no file: pending []); server/routes/memory_review.py pending_candidates -->
      Fail: the file exists and the chip counts candidates. Then write under this box whether you
      want one rejected: Reject on a candidate you choose is the only candidate step worth running
      today (see Known limits). Do not press Approve.

      **Seen:**
      ```
      [agent] PASS: `ls $BR/database/memory/distiller_state.json 2>&1 | tail -1` -> `ls: cannot access '.../sb5/brain/database/memory/distiller_state.json': No such file or directory` (sandbox brain copy); Needs review SOURCE chip `+ DISTILLER CANDIDATE · 0`.
      ```

## H. Cleanup (tab 2, then the terminal)

- [x] **H1. Archive the throwaway entries.** Click `All entries`, search `Checklist probe`. Open each
      active row in turn (heron, lynx, kestrel, the otter correction from D3, badger), press
      `ARCHIVE`, type `checklist cleanup` in `Reason`, and press `ARCHIVE`.
      Pass: after the last one, the search shows `NO MEMORIES MATCH`.
      <!-- src: web/src/screens/MemoryScreen.tsx EntryActions Archive, ListState empty "No memories" + " match" -->
      Fail: a row that cannot be archived (a red toast). Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: All entries + `Checklist probe` -> `5 ENTRIES` (#446, #445, #444, #443, #441); each archived with reason `checklist cleanup` (toasts `#441 archived` ... `#446 archived`); end: `0 ENTRIES` and `NO MEMORIES MATCH`. A live run needs its own cleanup.
      ```
- [x] **H2. None of them is active.** In the second terminal:
      ```
      sqlite3 "file:$HOME/projects/<user>_mind/database/memory/memory.db?mode=ro" "SELECT id, is_active, superseded_by IS NOT NULL FROM memory_entries WHERE content LIKE 'Checklist probe heron%' OR content LIKE 'Checklist probe otter%' OR content LIKE 'Checklist probe lynx%' OR content LIKE 'Checklist probe kestrel%' OR content LIKE 'Checklist probe badger%'"
      ```
      Pass: six lines, each `<id>|0|…`. The otter entry of B1 ends `|1` (superseded); the other five
      end `|0`.
      Fail: a line with `|1|` in the middle (still active). Paste the output.

      **Seen:**
      ```
      [agent] PASS: `sqlite3 "file:$BR/database/memory/memory.db?mode=ro" "SELECT id, is_active, superseded_by IS NOT NULL ..."` ->
      441|0|0
      442|0|1
      443|0|0
      444|0|0
      445|0|0
      446|0|0
      Six lines, all inactive; otter 442 superseded.
      ```

---

## Known limits

- **Approve fails today, until the brain's SIMP-D1-106 is fixed.** The distiller refuses every
  candidate whose session is on record (a date with milliseconds it cannot read), and the page shows
  the brain's refusal in a red toast. Not tried here: an approve writes memory.db. G1 also shows no
  candidate is pending on this machine.
- **Reject** is only worth running on a candidate you want rejected; with none pending, it is not
  tried (G1).
- **Accepted limit, DASH-D1-034 F4:** An entry with an expiry date is judged as if it had none (no
  active entry has one today, and the dashboard never sets one); the New memory hint's wording was
  fixed in the branch fix.
- **Fix it on an entry scoped `<user>_mind`** now writes its correction global, as New memory does.
  No entry has that scope (on 2026-10-17), so it is not tried here; the automated tests cover it.
- **A session link in the warn box** shows only for an entry the distiller wrote (it records its
  session). Every entry on 2026-10-17 reads `a session`.
- **Fix it's refusals** (an exact duplicate, a scope rule) are covered by the automated tests only.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard folder's branch and commit (P1). Reads only. |
| `<user>-dashboard` | Starts the dashboard server and opens the browser (P2). It may build the web app first. |
| `sqlite3 --version`, `grep -nE "^(MIN_IMPORTANCE…" memory_recall.py` | Shows the tool runs and recall's two limits (P3). Reads only. |
| `<user> memory write --content "Checklist probe …" … --scope <user>_dashboard` | Writes one throwaway memory (B1). Writes memory.db and the brain's daily log. |
| `cat data/memory-reviewed.json`, `sqlite3 "file:…?mode=ro" "SELECT …"` | Reads the reviewed list and the throwaway entries, read-only (D2, H2). |
| `ls …/distiller_state.json` | Shows whether the distiller has a queue (G1). Reads only. |

No step spends money. The writes are the throwaway memories (B1, D3, F2) and their archives and
restores (D4, E1, E2, H1), one id in the reviewed list (D1), and your marks.
