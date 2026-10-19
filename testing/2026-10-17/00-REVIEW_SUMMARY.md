# Review summary — 2026-10-17

User-facing digest of returned checklists. Not state: the queue lives in the ticket DB.

## 01-2026-10-17_dashboard-v1-manual-tests.md — 2026-10-17 21:58

**Result:** All 29 passed (E1/F1 failed on the first pass, fixed by the Evidence box and a rewritten F1); D2 passed at the user's word without knowing what it proves

**Tickets:**
- (none)

## 02-2026-10-17_captures-delete-duplicate-manual-tests.md — 2026-10-17 22:19

**Result:** All 13 passed: drag onto another capture adds nothing, Delete sends the screenshot to the trash and Restore brings it back, Duplicate makes one unassigned copy

**Tickets:**
- (none)

## 03-2026-10-17_navigation-sort-filter-manual-tests.md — 2026-10-18 01:32

**Result:** 74 of 78 steps passed; B7 failed for the user (notes order after a reload, DASH-D1-063, not reproduced), C10 not checkable (its filters matched no memories, checklist defect), E4 unmarked, F1 capture names unreadable (finding on DASH-D1-018); closed DASH-D1-005, 013, 015, 017, 020, 025, 027

**Tickets:**
- DASH-D1-063 — B7 failed: A reload keeps the panel.


**Amended 2026-10-18 (the user's words in chat; the runner had already turned the filed copy read only):** B7 changed to pass, "instruction error don't fix it"; E4 "i forgot to mark pass". DASH-D1-063 folded into DASH-D1-024 and both closed; DASH-D1-026 closed. Now 76 of 78; C10 and F1 stay open (DASH-D1-014, 018, 021).
## 04-2026-10-17_captures-filters-ui-manual-tests.md — 2026-10-18 02:13

**Result:** 41 of 41 passed: Captures filter chips (Assignment, Taken, Source, File type, Project, Ticket status) in the address through reload and Back, long toasts wrap, Select and Input on one line, focus rings; closed DASH-D1-022, 039, 040, 041

**Tickets:**
- (none)

## 05-2026-10-17_runner-filter-toolbar-manual-tests.md — 2026-10-19 01:55

**Result:** All 29 steps passed: 25 by the agent pass in a sandbox (DASH-D1-068) and confirmed by the user's ticks, P1-P3 and C4 (the hover tooltip) by the user; no fails. Known limit corrected: Captures scrolls sideways below about 485 px.

**Tickets:**
- DASH-D1-023 — Checklist runner: filter the steps to show only unmarked, failed or passed, with counts per state
- DASH-D1-036 — Checklist runner: Open .md and Preview reviewed.md toolbar actions (hand-off README §2)
- DASH-D1-042 — A long watched-folder path pushes the Captures badge out of the banner and adds a horizontal scrollbar

## 06-2026-10-17_captures-issues-verify-manual-tests.md — 2026-10-19 02:10

**Result:** 59 of 62 passed (53 by the agent pass, confirmed by the user's ticks; the user's own desktop steps A2, A5, C1, D3, F2 passed). Open: C6 and E20, stale quotes (the app works; rulings #441, #442), and B11 not run (the user read 'the next button' as a button). All three carried to 2026-10-19 re-test checklist 01.

**Tickets:**
- DASH-D1-008 — P5 captures: watch the screenshot folder, paste and drop anywhere on Review screens, the Captures grid with assign select (hand-off README §3, ARCHITECTURE §3)
- DASH-D1-009 — P6 issues: the issue editor with pins, expected/actual, repro steps with dictation, attached docs, packet with templates, Copy and Send (a bug ticket, R-D16), batch send, Log issue with screenshot from a failed checklist step (README §1, §1b, §2; DATA_MODEL)
- DASH-D1-010 — P7 Verify: the re-test queue and before/after compare (side by side, slider), auto-picked after-screenshot, Verified and Still broken through the ticket, spend and session history per issue (README §2b, §1b; ARCHITECTURE §5b)
- DASH-D1-019 — Issues page: sort (date reported, last updated, severity, spend) and filters by variables (status, severity, area, project, has screenshot, circling), kept in the address
- DASH-D1-028 — Verify queue: sort by date (fixed, reported), severity, waiting longest or project; filter by project and severity

## 19-2026-10-17_issues-save-drop-compact-manual-tests.md — 2026-10-19 02:18

**Result:** All 23 steps passed: 21 by the agent pass (DASH-D1-068) confirmed by the user's ticks; P2 and D1 (window snap) the user's.

**Tickets:**
- DASH-D1-057 — Issues page: dropping a screenshot on an issue gives no visual sign that it was attached
- DASH-D1-058 — Issues page: while writing a new issue in a narrow window, the existing issues stay visible in a side or top strip
- DASH-D1-059 — New issue: Save stays greyed out after filling in the form, with nothing saying which field it is waiting for
- DASH-D1-060 — New issue: the Area field does not say what belongs in it

## 18-2026-10-17_checklists-list-all-halfwidth-manual-tests.md — 2026-10-19 02:18

**Result:** All 16 steps passed: 14 by the agent pass (DASH-D1-068) confirmed by the user's ticks; P2 and B1 (window snap) the user's.

**Tickets:**
- DASH-D1-056 — Completed checklists do not show in the Checklists list: round 1 of simplex_dashboard (checklist 01) was not visible after it was filed
- DASH-D1-061 — Checklist runner: at half-screen width the text overlaps instead of reflowing

## 17-2026-10-17_sidemenu-scrollbars-manual-tests.md — 2026-10-19 02:19

**Result:** All 14 steps passed: 10 by the agent pass (DASH-D1-068) confirmed by the user's ticks; P2 and the scrollbar look (B1-B3) the user's.

**Tickets:**
- DASH-D1-054 — Side menu collapses: a button slides the Review / Workspace / Projects menu off to the left and brings it back
- DASH-D1-055 — Scrollbars match the C64 theme instead of the browser's generic bar

## 16-2026-10-17_runner-comments-sessions-paging-manual-tests.md — 2026-10-19 02:24

**Result:** All 13 steps passed: 10 by the agent pass (DASH-D1-068) confirmed by the user's ticks; P2, C1 and D2 (the user's DevTools throttle) the user's.

**Tickets:**
- DASH-D1-046 — Checklist runner hides text after an HTML comment marker written inside inline code or a ~~~ fence
- DASH-D1-049 — Minor (re-review Sessions): web/src/sessions/usePages.ts:1829-1864 a live re-read can overwrite a L…

## 15-2026-10-17_board-drag-manual-tests.md — 2026-10-19 02:25

**Result:** All 38 steps passed: 37 by the agent pass (DASH-D1-068) confirmed by the user's ticks; P3 the user's restart.

**Tickets:**
- DASH-D1-035 — Board: drag cards between columns to change status through the brain's ticket_update and closure guard, and card meta (captures, attempts, tokens, origin, going in circles) (hand-off README §8)

## 14-2026-10-17_memory-review-manual-tests.md — 2026-10-19 02:31

**Result:** 21 of 23 passed (20 by the agent pass, confirmed by the user's ticks; P2 the user's). A2 and D3 open: stale lines (the search finds #132 too; Save correction is never greyed since 151260f); corrected as C1 and C2 of the 2026-10-19 re-test checklist 01.

**Tickets:**
- DASH-D1-034 — Memory: Needs review tab (Correct / Fix it / Wrong) and a New memory dialog, mapped onto the brain's memory writes (hand-off README §7, ARCHITECTURE §5b)

## 13-2026-10-17_notes-manual-tests.md — 2026-10-19 02:32

**Result:** 28 of 29 passed (27 by the agent pass, confirmed by the user's ticks; P2 the user's). A1 open: stale 'greyed SAVE NOTE'; corrected as D1 of the 2026-10-19 re-test checklist 01.

**Tickets:**
- DASH-D1-029 — Notes page as the design hand-off specifies (per-project scratchpad, pin, Make issue, Save to memory), with sort by date and the standing-rule filters

## 12-2026-10-17_small-bugs-manual-tests.md — 2026-10-19 02:32

**Result:** 16 of 17 passed (15 by the agent pass, confirmed by the user's ticks; P2 the user's). A2 open: stale group list (ORIGIN added by cd5124f); corrected as E1 of the 2026-10-19 re-test checklist 01. Sections B, C, D all passed.

**Tickets:**
- DASH-D1-043 — Implementer (6b): the sort and filter toolbar takes about 400 px of height in a 1000 px tall window
- DASH-D1-044 — Minor (re-review 7a, out of scope): checklist_write.py:189 and checklists.py:151 still compute path…
- DASH-D1-045 — The shared filter row's Project chips show simplex_mind in uppercase (R-D12 says it keeps its lowercase)
- DASH-D1-047 — Captures: the issue label on a capture card is cut by UTF-16 units and can show half an emoji (web/src/captures/model.ts:120)

## 11-2026-10-17_docs-notes-manual-tests.md — 2026-10-19 02:36

**Result:** All 37 steps passed: 33 by the agent pass (DASH-D1-068) confirmed by the user's ticks; P2, F1 (Open in editor), H2 and H4 the user's.

**Tickets:**
- DASH-D1-032 — Docs & notes library: index each project's docs, notes, records and session logs, search them, read them, and attach them to an issue (hand-off README §4, ARCHITECTURE §4)

## 09-2026-10-17_rounds-manual-tests.md — 2026-10-19 02:37

**Result:** 29 of 30 passed (28 by the agent pass, confirmed by the user's ticks; P2 the user's). F1 open: stale LIVE badge (checklist 03 completed since); corrected as F1 of the 2026-10-19 re-test checklist 01.

**Tickets:**
- DASH-D1-031 — Rounds page as the design hand-off specifies (a ticket's manual-test rounds, pass/fail trend, step history, carried-over failures), with sort by date and the standing-rule filters

## 08-2026-10-17_memory-archive-manual-tests.md — 2026-10-19 02:37

**Result:** All 22 steps passed: 21 by the agent pass (DASH-D1-068) confirmed by the user's ticks; P2 the user's.

**Tickets:**
- DASH-D1-012 — Memory screen: an Archive button on a selected memory (the brain's retire, with a reason) and Restore on archived ones, so the user can read through and clean up memories

## 10-2026-10-17_sessions-manual-tests.md — 2026-10-19 02:38

**Result:** All 32 steps passed: 28 by the agent pass (DASH-D1-068) confirmed by the user's ticks; P2, A2, A3 and D2 (the user's live session) the user's.

**Tickets:**
- DASH-D1-030 — Sessions page as the design hand-off specifies, read from the brain's conversation history (list, transcript, tool calls, tokens), with sort by date and the standing-rule filters
- DASH-D1-033 — Overview: recent sessions table and context-budget meters (hand-off README §5)

## 07-2026-10-17_console-network-capture-manual-tests.md — 2026-10-19 02:41

**Result:** All 39 boxes ticked: 33 by the agent pass (DASH-D1-068, extension loaded in Chrome for Testing on a sandbox) confirmed by the user's ticks; P2, P4, D2, G5, G6 the user's; B6 (Chrome's permission prompt) ticked with the user's note 'skipped', so not tested.

**Tickets:**
- DASH-D1-011 — P8 console and network capture: the Manifest V3 browser extension posting the last 30 s with each screenshot, opt-in per origin, and the Captured context section (README §1b, ARCHITECTURE §5b)

