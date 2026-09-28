# Statusline awaiting count — manual tests (SIMP-D2-128)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-24_statusline-awaiting-count-manual-tests_reviewed.md`. Ticket SIMP-D2-128 closes only on your marks.

**Verified against:** 3e6aafbac5fb12f775c5eb22d33ce6e8a3a9a412 (dirty) — the changed file lives
outside the repo (`~/.claude/statusline.sh`, user config, not committed); the sha records the
brain checkout it was verified from.
**Covers:** ~/.claude/statusline.sh
**Branch under test:** animal-town — the statusline shows the ticket counts of whichever
project the current simplex_mind branch activates, so on `animal-town` it reads the Animal Town
ticket DB. On master/develop the same line shows the brain's own (SIMP) counts instead.

## Prerequisites

- [ x] Git Bash open (any directory — nothing here needs the venv or a `git pull`, because the
      changed script is not in the repo).
- [x ] In `H:/projects/simplex_mind`, `git branch --show-current` prints `animal-town`.

---

## A. The TICKETS line shows the awaiting count

- [x ] **A1. The awaiting count is visible in the statusline.**
      No command — look at the last line of the Claude Code statusline (bottom of this
      terminal) in a session launched from `H:/projects/simplex_mind`.
      Pass: the line ends with `⏳ <number> awaiting you (<number> feat)`, e.g. at authoring:
      `TICKETS  animal-town  361 active   C:0  H:21  M:141  L:199   ✓ 112 feat done   ⏳ 102 awaiting you (36 feat)`
      <!-- src: ~/.claude/statusline.sh DONE_PART / L8_LINE -->
      Fail: the line ends at `✓ 112 feat done` with no `⏳` segment (the pre-change output).
      Write the two numbers here: awaiting ____  feat ____

- [ x] **A2. The numbers match the ticket database.**
      ```
      py -c "import sqlite3;c=sqlite3.connect('H:/projects/PROJECT_ANIMAL_TOWN/database/tickets.db');print(c.execute(\"select count(*), sum(ticket_type='feature') from tickets where status='pending_user_verification'\").fetchone())"
      ```
      Pass: prints `(A, F)` where A and F equal the two numbers you wrote in A1 (at authoring:
      `(102, 36)`).
      Fail: either number differs from A1. Paste the output under this box.
      Expected — do not report: if a ticket was parked or closed in the last 30 seconds the
      statusline can lag by one refresh (it caches ticket counts for 30 s); wait 30 s and
      re-check A1.

- [x ] **A3. "active" still includes awaiting tickets.**
      No command — read the same line.
      Pass: `361 active` (or today's number) is unchanged by this work; the awaiting tickets are
      a subset of it, not subtracted from it.
      Expected — do not report: `active` is every ticket not done/won't-fix, so it counts the
      awaiting ones too. That is the pre-existing definition; this change only adds a segment.

---

## Known limits

- Not covered: a live increment (parking a ticket and watching the count rise) — that would
  mutate a real ticket just to test a display.
- The `⏳` segment is hidden entirely when nothing is awaiting you (count 0).
- Terminals without emoji support may render `⏳` as a box; the numbers are unaffected.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current` | Shows which project the statusline is reading (read-only) |
| `py -c "import sqlite3; …"` (A2) | Counts awaiting tickets straight from the Animal Town DB (read-only, no spend) |

Nothing here writes anything.
