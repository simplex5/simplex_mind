# Statusline awaiting checklists — manual tests (SIMP-L3-014)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-01_statusline-awaiting-checklists-manual-tests_reviewed.md`. Ticket SIMP-L3-014 closes only on your marks.

**Verified against:** `~/.claude/statusline.sh` sha1 `d6bef85841bf` (user config outside the repo; simplex_mind HEAD 14d6d49, unchanged)
**Covers:** /Users/blackstar/.claude/statusline.sh (line 4 block)
**Branch under test:** bx02-drone-code-stack — the statusline reads the tickets of the project the
current simplex_mind branch activates, so the expected output below is only valid on this branch.

## Prerequisites

- [ ] A terminal in `/Users/blackstar/projects/simplex_mind`. No venv needed; the steps only run the
      statusline script and `sqlite3`.
      ```
      cd /Users/blackstar/projects/simplex_mind
      ```
- [ ] `git branch --show-current` prints `bx02-drone-code-stack`.
- [ ] `shasum ~/.claude/statusline.sh | cut -c1-12` prints `d6bef85841bf`. A different value means
      the script changed after this checklist was written. Stop and report it.

---

## A. The new line in Claude Code

- [ ] **A1. The status bar has a 4th line listing tickets waiting on your checklist marks.**
      Look at the status bar under the prompt box in this Claude Code window. It may take up to
      30 seconds to update.
      Pass: a 4th line shaped like this (numbers change as tickets close):
      `⏳ AWAITING YOUR CHECKLISTS 9  ticket[checklist #]   HIGH 015[01] 021[02] 023[03] 028[04] 029[05]   MED 018[01] 019[01] 024[03] 025[04]`
      <!-- src: ~/.claude/statusline.sh line-4 awk END block -->
      Fail: only 3 lines, or the 4th line is missing a priority group. Paste the line under this box.
      How to read it: `015[01]` means ticket DCS-L3-015 waits on checklist `01-…` in today's
      `testing/2026-10-01/` folder. Groups run CRIT (red), HIGH (yellow), MED, LOW (dim).
      **Expected — do not report:** the 3rd line no longer ends in `⏳ 9 awaiting you (6 feat)`.
      The new line replaced that count.

- [ ] **A2. The line matches the ticket database.**
      ```
      sqlite3 ~/projects/bx02-drone-code-stack/database/tickets.db "SELECT priority, id, checklist FROM tickets WHERE status='pending_user_verification' ORDER BY priority, id;"
      ```
      Pass: every id printed appears once in the A1 line, under its priority, with the 2-digit
      prefix of its checklist file name in brackets.
      Fail: a ticket missing from the line, under the wrong priority, or with the wrong number.

## B. Edge cases (fake data, then cleaned up)

These steps write fake rows into the statusline's 30-second cache and render it straight away.
They touch no ticket database. Paste each block as one piece, because the cache expires after 30 s.

- [ ] **B1. Older checklists show their date, a ticket without a checklist shows `–`, and a group
      longer than 6 shows `+N`.**
      ```
      C="${TMPDIR%/}/claude_statusline_awaiting_bx02-drone-code-stack.cache"; { echo "critical|SIMP-L3-007|testing/2026-09-30/01-2026-09-30_x-manual-tests.md"; echo "high|DCS-L3-030|"; for i in 1 2 3 4 5 6 7 8; do echo "low|DCS-L3-10$i|/abs/testing/$(date +%Y-%m-%d)/0$i-x-manual-tests.md"; done; } > "$C"; echo '{}' | ~/.claude/statusline.sh | tail -1
      ```
      Pass: `⏳ AWAITING YOUR CHECKLISTS 10  ticket[checklist #]   CRIT 007[09-30/01]   HIGH 030[–]   LOW 101[01] 102[02] 103[03] 104[04] 105[05] 106[06] +2`
      Fail: `007[01]` without the date, `030[]`, or all 8 LOW tickets listed with no `+2`.

- [ ] **B2. With nothing awaiting, the line disappears.**
      ```
      C="${TMPDIR%/}/claude_statusline_awaiting_bx02-drone-code-stack.cache"; : > "$C"; echo '{}' | ~/.claude/statusline.sh | wc -l
      ```
      Pass: `3` (macOS `wc` pads it with leading spaces, which is expected)
      Fail: `4`.

- [ ] **B3. Clean up the fake data.**
      ```
      rm -f "${TMPDIR%/}"/claude_statusline_*.cache; echo '{}' | ~/.claude/statusline.sh | wc -l
      ```
      Pass: `4` (with leading spaces). The real data is back.
      Fail: `3` while tickets are still awaiting you.

---

## Known limits

- Only tested on macOS. The script is the Mac rebuild, and the Windows statusline is a separate file.
- Covers only the active project's tickets, the same scope as the TICKETS line. Brain (SIMP)
  tickets appear only on `master`/`develop`.
- A ticket parked without a checklist (a user-reported bug that is not user-facing) shows `[–]`.
  That is correct, not a missing file.

## Dev command appendix

| Command | What it does |
|---|---|
| `shasum ~/.claude/statusline.sh` | Fingerprints the script so you test the version this checklist describes |
| `sqlite3 …/tickets.db "SELECT …"` | Read-only query of the parked tickets |
| `echo '{}' \| ~/.claude/statusline.sh` | Renders the statusline once in the terminal, the same way Claude Code does |
| `rm -f $TMPDIR/claude_statusline_*.cache` | Deletes the statusline's 30-second caches. They rebuild on the next render |

Nothing here spends money or changes a ticket.
