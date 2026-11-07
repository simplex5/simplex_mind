# Statusline reset H:M:S — manual tests (SIMP-D4-007)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-07_statusline-reset-hms-manual-tests_reviewed.md`. Ticket SIMP-D4-007 closes only on your marks.

**Verified against:** bb70405
**Covers:** scripts/statusline.sh (`fmt_reset_hours`), live copy ~/.claude/statusline.sh
**Branch under test:** develop (simplex_mind) — this check is only valid on a checkout that carries the code.

## Prerequisites

- [ ] `git -C /home/developer/projects/simplex_mind branch --show-current` prints `develop`.
- [ ] `git -C /home/developer/projects/simplex_mind log --oneline -1 -- scripts/statusline.sh` prints a line starting `bb70405`.

---

## A. The countdowns

- [ ] **A1. The live statusline matches the repo copy.**
      ```
      cd /home/developer/projects/simplex_mind && diff scripts/statusline.sh ~/.claude/statusline.sh && echo SAME
      ```
      Pass: `SAME`.
      Fail: diff lines are printed.

- [ ] **A2. The reset countdowns read H:MM:SS.**
      Look at the bottom two lines of the Claude Code status bar (BLOCK and WEEK).
      Pass: each shows `RESETS` followed by hours:minutes:seconds, e.g. `RESETS 1:07:32` and `RESETS 128:07:32`.
      Fail: `RESETS 1h` style (whole hours) or `?`.
      Expected — do not report: the weekly one shows more than 24 hours (e.g. `128:07:32`); hours are not turned into days.
      Expected — do not report: the seconds do not tick every second; the status bar only redraws when Claude Code updates it.

---

## Known limits

- Not tested on macOS or Windows: the arithmetic is plain bash and unchanged elsewhere in the script.

## Dev command appendix

| Command | What it does |
|---|---|
| `diff scripts/statusline.sh ~/.claude/statusline.sh` | Compares the repo copy with the copy Claude Code runs |
| `git log --oneline -1 -- scripts/statusline.sh` | Shows the last commit that changed the statusline |
