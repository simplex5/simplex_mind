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

