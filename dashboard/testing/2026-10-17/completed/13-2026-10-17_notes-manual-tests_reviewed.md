# Notes, manual tests (DASH-D1-029)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `13-2026-10-17_notes-manual-tests_reviewed.md`. Ticket DASH-D1-029 closes only on your marks.

This checklist covers the **Notes** page (Workspace > Notes), a scratchpad per project:
- the composer, and editing a note;
- two tabs editing one note: the second save is refused and keeps your text;
- pin and Pinned first, the sorts, the chips and the search, all kept in the address;
- Save to memory, with its scope shown, and the duplicate refusal with its `Already on file` ids;
- Make issue: the new issue prefilled from the note, and the question before it replaces a draft;
- Delete, which only moves a note to Deleted, with Undo and Restore, and Forward after a Delete;
- Back and reload.

**What this changes. Read this before you start.**
- **Notes.** Every note this checklist writes starts with `CL13` or `Checklist probe`. Notes live in
  the dashboard's own `data/notes/` folder, not in the brain. Section I moves them to Deleted, where
  they stay: a note is never deleted for good.
- **One real memory.** Section E saves one note to memory: a real entry in `memory.db` at importance
  5, below recall's floor, so recall does not bring it into a session. Section I archives it.
- **One real bug ticket.** Section F turns a note into an issue: a real `DASH-…` bug ticket reported
  by you. Section I closes it as Won't fix.
- **Your new-issue draft.** Section F starts an unsaved new issue and replaces it. If you have an
  unsaved new issue you want to keep, save or copy it before section F.
- **This checklist's marks** are saved as always.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). No step needed a change.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Covers:** server/notes.py, server/routes/notes.py, server/routes/common.py, web/src/notes, web/src/issues/model.ts
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.
**Corrected:** re-stamped against e7c3eb9, the slice 3 branch fix (DASH-D1-048). The last edited
note's copy is now cleared when you delete that note here (DASH-D1-029 F5), so the new step G3
checks that Forward brings no editor back, and F5 is gone from Known limits. F4 is an accepted
limit: Known limits quotes it as the ticket records it. Saving a <user>_mind note as global moved
to a helper shared with New memory (`server/routes/common.py`); E1 and E2 read as before. Earlier:
re-stamped against 2302e49 (since 33030f9 only CLAUDE.md.ref and Needs review's Scope chips changed, none of this file's code).

**Run this checklist once.** The memory step finds its entry by the note's text. A second run would
write the same text again and be refused as a duplicate of the first run's archived entry.

**Tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the dashboard pages. Open a second tab on the same address.
- **Tab 3:** only in C2, a third tab on the same note.
- "The address" means tab 2's address bar.
- The dashboard shows labels, buttons, chips and badges in capitals. The Pass lines quote them as
  you see them.

## Prerequisites

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped as the brief says): git -C $DS branch --show-current; git log -1 --format=%h
      develop
      f572335
      f572335 is later than 3e00210. Your live folder still needs its own check.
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
      [agent] For you: the sandbox server runs through the brief's wrapper (python -m server --port 4404, printing '<user>_dashboard: http://127.0.0.1:4404/#token=...'), not the launcher, so its 'running on' line was not seen. web/dist was newer than every web/src file.
      ```
- [x] **P3. The terminal tools this checklist uses.** In a second terminal:
      ```
      ~/projects/<user>_mind/venv/bin/<user> ticket list --help | head -1; sqlite3 --version | cut -c1-6
      ```
      Pass: a line starting `usage: <user> ticket list`, then a version such as `3.45.1`.
      Fail: `No such file or directory` or `command not found`. Paste it.

      **Seen:**
      ```
      [agent] PASS: $BR/venv/bin/<user> ticket list --help | head -1; sqlite3 --version | cut -c1-6
      usage: <user> ticket list [-h]
      3.50.6
      ```

---

## A. The page (tab 2)

- [ ] **A1. Notes is under WORKSPACE, with its parts.** Click `Notes` in the SideNav.
      Pass:
      - `Notes` is the last item under `WORKSPACE`.
      - On the left, `PROJECTS`, then `All projects` with a count, then one row per registered
        project with its count.
      - On the right: the tabs `Notes` and `Deleted`, a `Search` box, the `Sort` select at
        `Date created` with `NEWEST FIRST`, a `Pinned first` switch that is on, the chips
        `PROJECT`, `PINNED` and `PROMOTED`, and the composer, a text box with
        `CTRL+ENTER TO SAVE` and a greyed `SAVE NOTE`.
      <!-- src: web/src/shell/Shell.tsx navSections (Workspace ... "/notes" "Notes"); web/src/notes/NotesScreen.tsx (notes-projects "Projects", "All projects", Tabs notes/deleted, Input "Search", SortControls NOTE_SORTS, Switch "Pinned first", FilterRow [projectFilter, PINNED_FILTER, PROMOTED_FILTER], Composer SAVE_KEYS, "Save note") -->
      Fail: no Notes item, or an error card. Paste what you see.

      **Seen:**
      ```
      [agent] FAIL (CHECKLIST STALE): headless Chrome 1440x900, sandbox port 4404: all of A1 holds (Notes is the last WORKSPACE item; PROJECTS, All projects 0 and one row per project with a count; tabs NOTES and DELETED, Search, Sort at 'Date created' with 'NEWEST FIRST', 'Pinned first' switch checked, chips PROJECT, PINNED, PROMOTED, composer with 'CTRL+ENTER TO SAVE') except 'a greyed SAVE NOTE': SAVE NOTE is enabled (disabled=false, green primary bg rgb(148, 224, 137)) and pressing it on an empty composer shows 'REQUIRED: WRITE THE NOTE' under 'NOTE* (REQUIRED)'. Changed by 151260f (DASH-D1-062: Save note carries a required star and says 'Required: ...' instead of staying greyed). Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/A1.png
      ```
- [x] **A2. A project in the left list targets the composer.** Click `<user>_dashboard` in the
      left list.
      Pass:
      - The address holds `project=<user>_dashboard`, and the row is lit.
      - The composer's placeholder reads `Jot something about <user>_dashboard…`.
      - The composer has no project select (one project is chosen).
      <!-- src: web/src/notes/NotesScreen.tsx projectItem (setQuery project), Composer (placeholder "Jot something about " + target + "…", Select only when project === null) -->
      Fail: the placeholder names another project. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: click <user>_dashboard: address /notes?project=<user>_dashboard, the row has aria-current=true, a green left bar and a tinted background (other rows none); composer placeholder 'Jot something about <user>_dashboard…'; 0 'Note project' selects.
      ```

## B. The composer (tab 2)

- [x] **B1. Ctrl+Enter saves a note.** Type this into the composer, then press Ctrl+Enter:
      ```
      Checklist probe for the dashboard notes test: the walrus kettle nine note is throwaway text saved to memory.
      ```
      Pass:
      - The composer empties, and a card shows the text, with today's date and time at its top
        left and the icons Edit, Pin and Delete at its top right.
      - Under the text: `MAKE ISSUE` and `SAVE TO MEMORY`.
      - The count line reads `1 NOTE`. If you have notes of your own, it reads one more
        <user>_dashboard note than before, followed by `OF <all your notes>`.
      <!-- src: web/src/notes/NotesScreen.tsx Composer (saveKeys Ctrl+Enter, setDraft("") after a save), NoteCard (CardHead localTime(note.time), IconButtons Edit / Pin / Delete, Make issue, Save to memory); server/routes/notes.py create_note -->
      Fail: a red toast, or the text stays in the composer. Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: after Ctrl+Enter the composer value is "", one card '2026-10-18 17:49 / Checklist probe for the dashboard notes test: the walrus kettle nine note is throwaway text saved to memory. / MAKE ISSUE / SAVE TO MEMORY' with icon buttons Edit, Pin, Delete; count line '0 NOTES' before, '1 NOTE' after (the sandbox had no notes). Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/B1.png
      ```
- [x] **B2. SAVE NOTE saves a note of two lines.** Type these two lines (Enter between them) and
      press `SAVE NOTE`:
      ```
      CL13 scratch: first draft of a note
      This line is the second one.
      ```
      Then the same way, a third note:
      ```
      CL13 test issue: the clock wraps under the title
      Seen on the Overview at 1280 pixels.
      ```
      Pass: three cards, newest first: the `CL13 test issue` note on top, then the `CL13 scratch`
      note, then the `Checklist probe` note. Each keeps its line break.
      <!-- src: web/src/notes/model.ts NOTE_SORTS (created, defaultDir desc); server/notes.py NoteStore.list (newest first), clean_text (line ends kept as \n) -->
      Fail: another order, or the two lines run together. Paste the cards.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: cards top to bottom: 'CL13 test issue: the clock wraps under the title / Seen on the Overview at 1280 pixels.', 'CL13 scratch: first draft of a note / This line is the second one.', 'Checklist probe ...'. The text element holds "CL13 scratch: first draft of a note\nThis line is the second one." with white-space pre-wrap.
      ```
- [x] **B3. With every project shown, the composer asks which one.** Click `All projects` in the
      left list. In the composer's project select (bottom right of the composer) choose
      `<user>_mind`, type `CL13 brain note: saved global` and press `SAVE NOTE`.
      Pass:
      - The select is there only now, and starts at `<user>_mind`.
      - Every card now shows its project as a badge: the new one `<user>_mind`, the other three
        `SIMPLEX_DASHBOARD`.
      <!-- src: web/src/notes/NotesScreen.tsx Composer (picked defaults to BRAIN_PROJECT, Select "Note project" when project === null), CardHead (showProject Badge keepProductName) -->
      Fail: no select, or the note lands in another project. Paste the badge.
      > Expected, do not report: the badge writes `<user>_mind` in lowercase and the other
      > projects in capitals. Only the product name keeps its own case there (ruling R-D12).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: on All projects a 'Note project' select appears (none under one project, A2) with value <user>_mind. After SAVE NOTE: 4 NOTES, card badges '<user>_mind' on 'CL13 brain note: saved global' and 'SIMPLEX_DASHBOARD' on the other three.
      ```

## C. Edit, and two tabs on one note (tabs 2 and 3)

- [x] **C1. Edit opens an editor, and Back closes it.** Click `<user>_dashboard` in the left list
      again. On the `CL13 scratch` card, click the Edit (pencil) icon.
      Pass:
      - The address now also holds `id=n2026…`, and the card shows its text in an editor with
        `CTRL+ENTER TO SAVE · ESCAPE TO CANCEL`, `CANCEL` and `SAVE`.
      - Press the browser's Back: the editor closes and the card shows its text again. The address
        has no `id=`.
      - Click Edit again, change the first line to `CL13 scratch: edited once`, and press `SAVE`.
        The card shows the new text and, beside its date, `edited <date and time>`.
      <!-- src: web/src/notes/NotesScreen.tsx act.edit (openItem "id"), NoteEditor (SAVE_KEYS + " · Escape to cancel", Cancel, Save), CardHead ("edited " + localTime(note.edited)); server/notes.py update (edited stamped when the text changes) -->
      Fail: Back leaves the page, or no `edited` stamp. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: Edit: address '/notes?project=<user>_dashboard&id=n20261018T214906-86c14f', editor with 'CTRL+ENTER TO SAVE · ESCAPE TO CANCEL / CANCEL / SAVE'. Browser Back: address '/notes?project=<user>_dashboard', editor gone, card text back. Edit, first line 'CL13 scratch: edited once', SAVE: card reads '2026-10-18 17:49 / edited 2026-10-18 17:50 / CL13 scratch: edited once / This line is the second one.'
      ```
- [x] **C2. The second save from another tab is refused, and your text is kept.**
      1. In tab 2, click Edit on the `CL13 scratch` card. Copy the address.
      2. Open a new tab (tab 3) and paste the address. The same editor opens there.
      3. In tab 3, change the first line to `CL13 scratch: saved in tab 3` and press `SAVE`.
      4. In tab 2, whose editor still shows `CL13 scratch: edited once`, change the first line to
         `CL13 scratch: typed in tab 2` and press `SAVE`.

      Pass:
      - In tab 2, a red box opens above the text: `This note was changed elsewhere since you opened
        it, so Save was refused. Your text is still here; its newer text is below. Load the newer
        text to edit and save that (copy yours first to keep it).`
      - Under that line: the newer text, starting `CL13 scratch: saved in tab 3`, and a
        `LOAD THE NEWER TEXT` button.
      - The editor still holds `CL13 scratch: typed in tab 2`, and `SAVE` is greyed.
      - Click `LOAD THE NEWER TEXT`: the editor now holds `CL13 scratch: saved in tab 3`, the red
        box is gone, and `SAVE` works again. Press `CANCEL`, and close tab 3.
      <!-- src: web/src/notes/NotesScreen.tsx NoteEditor (base = baseOf(note) at open, newer from the 409's note, CHANGED_ELSEWHERE_LINE, "Load the newer text", ready false while newer); server/routes/notes.py patch_note (NoteStale -> 409 {error, note}); server/notes.py update (base != base_of(note)) -->
      Fail: tab 2's save goes through and the card reads `typed in tab 2` (the tab 3 text lost
      unseen), or tab 2's text is gone. Paste the card's text.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404, two pages in one browser: tab 3 saved 'CL13 scratch: saved in tab 3'. Tab 2 (editor still 'edited once') typed 'typed in tab 2', SAVE: red box 'This note was changed elsewhere since you opened it, so Save was refused. Your text is still here; its newer text is below. Load the newer text to edit and save that (copy yours first to keep it).', then 'CL13 scratch: saved in tab 3 / This line is the second one. / LOAD THE NEWER TEXT'. Editor still 'CL13 scratch: typed in tab 2', SAVE disabled=true. LOAD THE NEWER TEXT: editor 'CL13 scratch: saved in tab 3', red box gone, SAVE disabled=false. CANCEL, tab 3 closed. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/C2.png
      ```

## D. Pin, Pinned first, sorts, chips and search (tab 2)

- [x] **D1. Pin lifts a note to the top.** On the oldest card (`Checklist probe …`, at the bottom),
      click the Pin icon.
      Pass:
      - The card moves to the top, gets a green border and a `PINNED` badge.
      - Its icon is now Unpin. No `edited` stamp appears (a pin is not an edit).
      <!-- src: web/src/notes/model.ts sortNotes (pinned first unless pinfirst=0); NotesScreen.tsx NoteCard (border phosphor, Badge "Pinned", label Unpin); server/notes.py update (pinned does not stamp edited) -->
      Fail: the card stays at the bottom. Paste the order.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: Pin on the walrus card: order becomes 'Checklist probe ... | CL13 test issue ... | CL13 scratch ...'; that card has border rgb(148, 224, 137) (others rgb(42, 36, 68)), a 'PINNED' badge, buttons 'Edit,Unpin,Delete,...', and no 'edited' stamp. Green colour judgment left to you. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/D1.png
      ```
- [x] **D2. Pinned first off, and the Last edited sort.** Turn the `Pinned first` switch off.
      Pass:
      - The address holds `pinfirst=0`, and the pinned card goes back to the bottom, by its date.
      - Pick `Last edited` in the `Sort` select: the address holds `sort=edited`, and the
        `CL13 scratch` card (edited in C2) is on top.
      - Pick `Date created` again and turn `Pinned first` back on: `pinfirst=` leaves the address.
      <!-- src: web/src/notes/model.ts PIN_FIRST_KEY "pinfirst", pinFirst, NOTE_SORTS (edited: n.edited ?? n.time); NotesScreen.tsx Switch (setQuery pinfirst "0" or null) -->
      Fail: the order does not change, or the address does not. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: switch off: address '...&pinfirst=0', order 'CL13 test issue | CL13 scratch | Checklist probe' (pinned card at the bottom by date). Last edited: '...&pinfirst=0&sort=edited', 'CL13 scratch' on top. Date created and switch on: address '/notes?project=<user>_dashboard&sort=created', no pinfirst=.
      ```
- [x] **D3. The Pinned chips and the search.** Click `+ PINNED` in the `PINNED` chips.
      Pass:
      - The address holds `pinned=yes`, only the pinned card stays, and the count line reads
        `1 NOTE OF <n>`, where `<n>` counts every note of every project (4 when these are your only
        notes).
      - Remove the tag with its `×`. Type `kettle` in `Search`: after a moment the address holds
        `q=kettle` and only the `Checklist probe` card stays. Clear the box.
      <!-- src: web/src/notes/model.ts PINNED_FILTER (yes "Pinned"), matches (case-blind); NotesScreen.tsx count line (shown + " of " + all), SEARCH_DEBOUNCE_MS -->
      Fail: other cards stay. Paste the count line.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: + PINNED: '...&pinned=yes', count '1 NOTE OF 4', only note-n20261018T214905-bf1b55 (Checklist probe). Tag removed, 'kettle' typed: '...&q=kettle', '1 NOTE OF 4', only the Checklist probe card. Box cleared: q= gone.
      ```
- [x] **D4. Reload keeps the view.** Click `+ NOT PROMOTED` in the `PROMOTED` chips and pick
      `Last edited`. Then press F5.
      Pass: after the reload, the address still holds `project=<user>_dashboard`,
      `promoted=none` and `sort=edited`, and the list is the same. Remove the tag and pick
      `Date created`.
      <!-- src: web/src/notes/model.ts PROMOTED_FILTER (none "Not promoted"); NotesScreen.tsx (the view is the URL) -->
      Fail: the filter or sort is lost. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: + NOT PROMOTED and Last edited: '/notes?project=<user>_dashboard&sort=edited&promoted=none'. After reload the same address and the same order 'Checklist probe | CL13 scratch | CL13 test issue'. Tag removed and Date created picked after.
      ```

## E. Save to memory (tab 2, then the terminal)

- [x] **E1. A <user>_mind note is saved global; the dialog says so.** Click `All projects`. On the
      `CL13 brain note: saved global` card, press `SAVE TO MEMORY`.
      Pass:
      - A dialog `SAVE NOTE TO MEMORY` shows the note's text, `Type` at `fact`, `Importance` at `5`.
      - Its `SCOPE` line reads `global`, then `<user>_mind's own notes are global`.
      - When your <user>_mind checkout is on the `<user>_dashboard` branch (as on 2026-10-17), a
        last line reads `The brain also tags it project:<user>_dashboard, its own branch's project,
        not the note's (SIMP-D1-104).`
      - Press `CANCEL`. Nothing is written.
      <!-- src: web/src/notes/NotesScreen.tsx MemoryDialog (title "Save note to memory", type "fact", IMPORTANCE_DEFAULT 5, memory-scope, "<user>_mind's own notes are global", brainTagLine(activeProject) when activeProject !== note.project); web/src/notes/model.ts memoryScope; server/routes/common.py MEMORY_SCOPE_FOR_BRAIN, memory_scope (imported by server/routes/notes.py) -->
      Fail: the scope reads `<user>_mind`. Paste the dialog.
      > Expected, do not report: the tag line names the project of your <user>_mind checkout's
      > branch, and is not shown when that branch is no project's. It is the brain's open bug
      > SIMP-D1-104, which the dialog only reports.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404 (sandbox brain on branch <user>_dashboard): dialog 'SAVE NOTE TO MEMORY / CL13 brain note: saved global / TYPE (fact) / IMPORTANCE (5) / SCOPE / global / <user>_mind's own notes are global / The brain also tags it project:<user>_dashboard, its own branch's project, not the note's (SIMP-D1-104). / CANCEL / SAVE TO MEMORY'. CANCEL closed it; sandbox memory.db has 0 rows LIKE 'CL13 brain note%'.
      ```
- [x] **E2. Save the walrus note to memory.** Click `<user>_dashboard` in the left list. On the
      pinned `Checklist probe …` card, press `SAVE TO MEMORY`. Leave `fact` and `5`, and press the
      dialog's `SAVE TO MEMORY`. Write the number from the toast in this step's Evidence box
      Pass:
      - Before you press it: the `SCOPE` line reads `<user>_dashboard`, with no tag line.
      - After: a toast `Saved to memory as #<a number>`, the dialog closes, and the card shows a
        green badge `→ MEMORY #<that number>`.
      - The card's `MAKE ISSUE` and `SAVE TO MEMORY` are greyed: a note becomes one issue or one
        memory.
      <!-- src: web/src/notes/NotesScreen.tsx onSavedToMemory (toast "Saved to memory as #" + memory_id), CardHead promoted Badge "→ " + promotedLabel, NoteCard promotedTitle; server/routes/notes.py save_to_memory (write_to_memory source "user", scope memory_scope(project), promoted memory) -->
      Fail: a red box in the dialog, or no badge. Paste the dialog.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: before saving the SCOPE line reads '<user>_dashboard' with no tag line. After: toast 'Saved to memory as #439', dialog closed, card '2026-10-18 17:49 / PINNED / → MEMORY #439 / ...', MAKE ISSUE and SAVE TO MEMORY disabled. Memory number in the sandbox: 439. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/E2.png
      ```
- [x] **E3. The memory is real, in the note's scope.** In the second terminal:
      ```
      sqlite3 "file:$HOME/projects/<user>_mind/database/memory/memory.db?mode=ro" "SELECT id, type, importance, scope, source, is_active FROM memory_entries WHERE content LIKE 'Checklist probe for the dashboard notes test:%'"
      ```
      Pass: one line, `<the E2 number>|fact|5|<user>_dashboard|user|1`.
      <!-- src: server/routes/notes.py save_to_memory (entry_type, importance, scope, MEMORY_SOURCE "user") -->
      Fail: no line, or another scope. Paste the output.

      **Seen:**
      ```
      [agent] PASS: the same query on the sandbox memory.db ($BR/database/memory/memory.db, mode=ro):
      439|fact|5|<user>_dashboard|user|1
      The live memory.db has no such row.
      ```
- [x] **E4. The same text again is refused, naming the entry on file.** In the composer (still on
      <user>_dashboard), paste the walrus text from B1 again and press Ctrl+Enter. On this new card,
      press `SAVE TO MEMORY`, then the dialog's `SAVE TO MEMORY`.
      Pass:
      - The dialog stays open with a red box. Its text starts `Refused: near-duplicate of #<the E2
        number> (100% of this entry's words are already in it, scope <user>_dashboard):`, quotes
        the start of the walrus note, and ends `if both should exist, rerun with --allow-duplicate.`
      - Under it: `ALREADY ON FILE` and one red badge `#<the E2 number>`, and no other number.
      - Click the badge: the Memory page opens on that entry (`/memory?id=<the number>`). Press the
        browser's Back to come back to Notes, and the dialog is closed. The new card has no badge.
      <!-- src: web/src/notes/NotesScreen.tsx MemoryDialog (refusal text + ids, "Already on file", AppLink "/memory?id="); server/routes/notes.py save_to_memory (409 {error, ids: _refused_ids: db_result duplicate_of / existing_id only}); <user>_mind memory_write.py check_duplicate ("Refused: near-duplicate of #N (P% of this entry's words are already in it, scope S): ...") -->
      Fail: the note is saved (a toast `Saved to memory as …`), or another id shows beside it. Paste
      the red box.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: the walrus text again as a new card, SAVE TO MEMORY twice: dialog stays open, no toast, red text 'Refused: near-duplicate of #439 (100% of this entry's words are already in it, scope <user>_dashboard): "Checklist probe for the dashboard notes test: the walrus kettle nine note is throwaway text saved…" — if this replaces it, rerun with --supersedes 439; if both should exist, rerun with --allow-duplicate.' then 'ALREADY ON FILE / #439' (one link, /memory?id=439). Click: address /memory?id=439. Back: /notes?project=<user>_dashboard, no dialog, the new card has no badge. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/E4.png
      ```

## F. Make issue (tab 2)

- [x] **F1. An unsaved new issue is not replaced without asking.** Click `Issues`, then
      `NEW ISSUE`. In its title, type `CL13 unsaved draft`. Do not save. Click `Notes` and
      `<user>_dashboard`, and on the `CL13 test issue …` card press `MAKE ISSUE`.
      Pass:
      - A dialog `REPLACE THE UNSAVED NEW ISSUE?` with the line `You have an unsaved new issue. Make
        issue replaces it with this note, and the unsaved one is lost.`, and the buttons `CANCEL`
        and a red `REPLACE THE DRAFT`.
      - Press `CANCEL`: you stay on Notes, and nothing opens.
      <!-- src: web/src/notes/NotesScreen.tsx act.makeIssue (draftHasContent(readIssueDraft())), replace dialog title, REPLACE_DRAFT_LINE, "Replace the draft" -->
      Fail: the Issues form opens at once. Say so.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: NEW ISSUE with title 'CL13 unsaved draft', then Notes > <user>_dashboard > MAKE ISSUE on the CL13 test issue card: dialog 'REPLACE THE UNSAVED NEW ISSUE? / You have an unsaved new issue. Make issue replaces it with this note, and the unsaved one is lost. / CANCEL / REPLACE THE DRAFT' (class spx-btn--danger). CANCEL: still /notes?project=<user>_dashboard, no dialog. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/F1.png
      ```
- [x] **F2. Replace: the new issue is prefilled from the note.** Press `MAKE ISSUE` again, then
      `REPLACE THE DRAFT`.
      Pass:
      - The Issues screen opens on the new issue form, and the address holds `id=new` and
        `from_note=n2026…`.
      - The project select reads `<user>_dashboard`.
      - The title reads `CL13 test issue: the clock wraps under the title` (the note's first line).
      - `Actual` holds the whole note, both lines. `CL13 unsaved draft` is gone.
      <!-- src: web/src/notes/NotesScreen.tsx openIssueFrom (writeIssueDraft(noteDraft(note)), navigate "/review/issues?id=new&from_note="); web/src/issues/model.ts noteDraft (project, title = first non-blank line up to NOTE_TITLE_MAX 80, actual = whole text) -->
      Fail: an empty form, or the old draft's title. Paste the title.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: REPLACE THE DRAFT: address '/review/issues?id=new&from_note=n20261018T214908-6f43b4', project select '<user>_dashboard', Title "CL13 test issue: the clock wraps under the title", Actual "CL13 test issue: the clock wraps under the title\nSeen on the Overview at 1280 pixels."; no field holds 'CL13 unsaved draft'.
      ```
- [x] **F3. Saving the issue marks the note.** Press `SAVE`. Write the id from the form's label
      in this step's Evidence box. Then click `Notes` and `<user>_dashboard`.
      Pass:
      - The form's label reads `DASH-D1-NNN · SIMPLEX_DASHBOARD`, and the address has no
        `from_note=`.
      - On Notes, the `CL13 test issue` card has a green badge `→ ISSUE DASH-D1-NNN`, and its
        `MAKE ISSUE` and `SAVE TO MEMORY` are greyed.
      - Click the badge: the Issues screen opens on that issue. Press Back.
      <!-- src: web/src/issues/IssuesScreen.tsx onCreated (PATCH /api/notes/<from_note> promoted {kind issue, id}, setQuery from_note null); server/routes/notes.py _issue_promotion; web/src/notes/model.ts promotedHref, promotedLabel -->
      Fail: no badge after 5 seconds, or a red toast `… is created, but its note is not marked`.
      Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: SAVE: address '/review/issues?id=DASH-D1-069' (no from_note=), label 'DASH-D1-069 · SIMPLEX_DASHBOARD', no toast. On Notes the card reads '→ ISSUE DASH-D1-069', MAKE ISSUE and SAVE TO MEMORY disabled. Badge link 'Open issue DASH-D1-069' opens /review/issues?id=DASH-D1-069; Back returns to /notes?project=<user>_dashboard. The ticket is in the sandbox dash tickets.db only (bug, open, user_report). Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/F3.png
      ```

## G. Delete, Undo, Deleted and Restore (tab 2)

- [x] **G1. Delete moves the note away, and Undo brings it back.** On the `CL13 scratch` card,
      click the Delete (bin) icon.
      Pass:
      - The card goes, and a toast reads `Deleted notes are kept: open Deleted to restore one.` with
        `UNDO`. There is no confirm dialog.
      - Click `UNDO` within 8 seconds: a toast `Note restored`, and the card is back.
      <!-- src: web/src/notes/NotesScreen.tsx act.remove (apiDelete, DELETED_LINE toast with Undo -> restore), restore (toast "Note restored"); web/src/shell/toast.tsx ACTION_TOAST_MS 8000 -->
      Fail: the card stays, or Undo does nothing. Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: Delete on CL13 scratch: card gone, no dialog, toast 'Deleted notes are kept: open Deleted to restore one. UNDO'. UNDO: toast 'Note restored', card back.
      ```
- [x] **G2. The Deleted view, and Restore.** Delete the `CL13 scratch` card again and let the toast
      go. Click the `Deleted` tab.
      Pass:
      - The address holds `view=deleted`. The `Sort` select reads `Date deleted`, and there is no
        `Pinned first` switch and no composer.
      - The line `Deleted notes are kept here; Restore puts one back.`, then the `CL13 scratch`
        card with `deleted <date and time>` and a `RESTORE` button.
      - Press `RESTORE`: a toast `Note restored`, and the card leaves the Deleted view. Click the
        `Notes` tab: it is back there, with its `edited` stamp.
      <!-- src: web/src/notes/NotesScreen.tsx (deletedView: DELETED_SORTS, no Switch, no Composer, line, DeletedCard "deleted " + localTime, Restore); web/src/notes/model.ts DELETED_SORTS; server/notes.py delete / restore (moved to deleted/ and back) -->
      Fail: no `RESTORE`, or the note does not come back. Paste the view.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: deleted again, toast gone after 9.5 s. Deleted tab: address '...&view=deleted', Sort 'Date deleted', no switch, no composer, 'DELETED NOTES ARE KEPT HERE; RESTORE PUTS ONE BACK. / 1 DELETED NOTE / 2026-10-18 17:49 / edited 2026-10-18 17:50 / deleted 2026-10-18 17:55 / CL13 scratch: saved in tab 3 / ... / RESTORE'. RESTORE: toast 'Note restored', card leaves Deleted; on Notes it is back with 'edited 2026-10-18 17:50'. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/G2.png
      ```
- [x] **G3. Forward after deleting the note you were editing brings no editor back.** On the
      `CL13 scratch` card, click the Edit (pencil) icon: the address gains `id=n2026…`. Then click
      that card's Delete (bin) icon (do not click `UNDO`), and then the browser's Forward button.
      Pass:
      - After Delete: the editor and the card are gone, the address has no `id=`, and the toast
        `Deleted notes are kept: open Deleted to restore one.` shows.
      - After Forward: the address holds `id=n2026…` again, but neither the `CL13 scratch` card
        nor its editor comes back, and no line `This note was deleted elsewhere. …` shows.
      - Then click the `Deleted` tab, press `RESTORE` on the `CL13 scratch` card (a toast
        `Note restored`), and click the `Notes` tab: the card is back.
      <!-- src: web/src/notes/NotesScreen.tsx act.remove (lastEditing cleared when it holds the deleted note, closeItem("id")), kept and held (an editor kept only for a note it last saw, HELD_GONE_LINE), restore (toast "Note restored"); web/src/router.tsx closeItem (history.back from an item opened from the list) -->
      Fail: after Forward, the `CL13 scratch` editor is back with the line `This note was deleted
      elsewhere. Your text is kept here until you close the editor: copy it first. Restore the note
      from Deleted to edit it again.` (the page before the slice 3 branch fix). Paste what you see.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: Edit: '...&id=n20261018T214906-86c14f'. Delete: address '/notes?project=<user>_dashboard', card and editor gone (only the composer textarea), toast 'Deleted notes are kept: open Deleted to restore one.'. Forward: address has id=n20261018T214906-86c14f again, no card, no editor, no 'This note was deleted elsewhere' line. Deleted > RESTORE: toast 'Note restored'; Notes tab: card back.
      ```

## H. Back (tab 2)

- [x] **H1. Back from an open editor returns to the list as it is.** Type `CL13` in `Search` and
      wait for `q=CL13` in the address. Click Edit on the `CL13 scratch` card, then the Back arrow
      in the top bar.
      Pass: the editor closes, and the address still holds `project=<user>_dashboard` and
      `q=CL13`. Clear the search box.
      <!-- src: web/src/shell/back.tsx parentOf ("/notes" with id: without("id")), goBack (history.back) -->
      Fail: Back loses the search, or leaves Notes. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: search CL13: '/notes?project=<user>_dashboard&q=CL13'; Edit adds '&id=n20261018T214906-86c14f'; top-bar Back: '/notes?project=<user>_dashboard&q=CL13', editor closed. Box cleared after.
      ```

## I. Cleanup (tab 2, then the terminal)

- [x] **I1. Close the test issue as Won't fix.** Click `Issues`, open your F3 issue, and choose
      `Won't fix...` in its `STATUS` select. Type `CL13 test issue, nothing to fix` and press
      `WON'T FIX`.
      Pass: a dialog `WON'T FIX DASH-D1-NNN` with the line
      `Why will this not be fixed? The reason is kept in the ticket's notes.`, and after it the
      status badge reads `WON'T FIX`.
      <!-- src: web/src/issues/IssueEditor.tsx WontFixDialog, WONT_FIX_LINE, statusOptions ("Won't fix..."); server/routes/issues.py _status wont_fix (reason as user_confirmed) -->
      Fail: a red line under Reason. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: STATUS 'Won't fix...': dialog 'WON'T FIX DASH-D1-069 | Why will this not be fixed? The reason is kept in the ticket's notes. | REASON | CANCEL | WON'T FIX'; reason typed, WON'T FIX: dialog closed, row 'DASH-D1-069 / MINOR / WON'T FIX'. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/13-2026-10-17_notes-manual-tests/I1.png
      ```
- [x] **I2. Archive the test memory.** Click `Memory` in the SideNav, type `walrus` in `Search`, and
      click the one row. Press `ARCHIVE`, type `checklist cleanup` in `Reason`, and press the red
      `ARCHIVE`.
      Pass:
      - The dialog `ARCHIVE MEMORY #<the E2 number>?` reads `Recall already leaves it out at
        importance 5 (the floor is 6); archiving takes it off the active list. Nothing is deleted;
        you can restore it from Archived.`
      - After it, a toast `#<the E2 number> archived` with `UNDO` (do not click it).
      <!-- src: web/src/screens/MemoryScreen.tsx EntryActions (ReasonDialog "Archive memory #" + id + "?", archiveLine), archive() toast; web/src/screens/memoryModel.ts archiveLine (below_importance) -->
      Fail: the dialog says it stops being recalled, or a red toast. Paste it.
      > Expected, do not report: this entry has no `Is it right?` box. You wrote it yourself
      > (source `user`), and Needs review only lists what Claude or a tool wrote.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: Memory, search walrus: one row '#439 / FACT / imp 5 / <user>_dashboard / Checklist probe ...'. ARCHIVE: dialog 'ARCHIVE MEMORY #439? / Recall already leaves it out at importance 5 (the floor is 6); archiving takes it off the active list. Nothing is deleted; you can restore it from Archived. / REASON / CANCEL / ARCHIVE' (danger button). After: toast '#439 archived UNDO' (not clicked).
      ```
- [x] **I3. Move the CL13 notes to Deleted.** Click `Notes`, then `All projects`. Press the
      Delete icon on each of the five test cards (the three `CL13 …` notes, and the two
      `Checklist probe …` notes).
      Pass: the Notes tab shows none of them; the Deleted tab lists all five.
      <!-- src: web/src/notes/NotesScreen.tsx act.remove; server/notes.py delete (a promoted note can be deleted too) -->
      Fail: a card refuses to go (a red toast). Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4404: All projects, Delete on each CL13 / Checklist probe card, no error toast: Notes tab 0 cards; Deleted tab lists 'CL13 scratch | CL13 test issue | CL13 brain note | Checklist probe | Checklist probe' (5). Files moved to $DS/data/notes/deleted/.
      ```
- [x] **I4. The ticket is closed and the memory archived.** In the second terminal:
      ```
      cd ~/projects/<user>_mind && venv/bin/<user> ticket list --target <user>_dashboard --all --query "CL13 test issue" | grep -E "^DASH-"; sqlite3 "file:$HOME/projects/<user>_mind/database/memory/memory.db?mode=ro" "SELECT id, is_active FROM memory_entries WHERE content LIKE 'Checklist probe for the dashboard notes test:%'"
      ```
      Pass: one row with your F3 id and `wont_fix`, then one line `<the E2 number>|0`.
      Fail: an `open` row, or `|1`. Paste the output.

      **Seen:**
      ```
      [agent] PASS: cd $BR; same commands on the sandbox (ticket list via $BR/venv/bin/<user>, sqlite3 on $BR memory.db):
      DASH-D1-069  bug   wont_fix  medium    user_report    <user>_dashboard  CL13 test issue: the clock wraps under the title
      439|0
      A live run needs its own cleanup.
      ```

---

## Known limits

Accepted limit, recorded on DASH-D1-029:
- **F4:** If you delete a note in another tab, Make issue in this tab still creates the issue; the
  note is then not marked as made into an issue, and a red message says so.

Fixed in the slice 3 branch fix (DASH-D1-048):
- **F5:** Forward after you delete a note you were editing no longer brings its editor back (G3).
  The replace dialog's line had a lost space in the code only; it read correctly on screen.

Not covered here:
- **A near-duplicate that only warns** (60% to 85% of the words already on file): the save goes
  through with a yellow toast naming the entry. Covered by the automated tests only.
- **An exact duplicate of an archived entry** is refused too, as `Refused: this text is already in
  memory as #N`; it is why this checklist runs once.
- **Text over 20,000 characters**: the composer counts it and greys Save; not tried here.
- **The tag line (E1)** reports the brain's own bug SIMP-D1-104; the dashboard does not fix it.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard folder's branch and commit (P1). Reads only. |
| `<user>-dashboard` | Starts the dashboard server and opens the browser (P2). It may build the web app first. |
| `<user> ticket list --help`, `sqlite3 --version` | Shows that the tools run (P3). Reads only. |
| `sqlite3 "file:…/memory.db?mode=ro" "SELECT … LIKE 'Checklist probe for the dashboard notes test:%'"` | Reads the test memory, read-only (E3, I4). |
| `<user> ticket list --target <user>_dashboard --all --query "CL13 test issue"` | Shows the test ticket's status (I4). Reads only. |

No step spends money. The writes are the test notes (data/notes/), the one memory (E2, archived in
I2), the one bug ticket (F3, closed in I1), and your marks.
