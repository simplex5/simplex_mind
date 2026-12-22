# Statusline reset countdowns — manual tests (SIMP-D4-007)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-07_statusline-reset-hms-manual-tests_reviewed.md`. Ticket SIMP-D4-007 closes only on your marks.

**Verified against:** 52479fb
**Covers:** scripts/statusline.sh (`fmt_reset_hours`), live copy ~/.claude/statusline.sh
**Branch under test:** develop (simplex_mind) — this check is only valid on a checkout that carries the code.

## Prerequisites

- [ ] `git -C /home/<user>/projects/simplex_mind branch --show-current` prints `develop`.

      **Evidence:**
      ```
      <user>@<host>:~/projects/simplex_mind$ git -C /home/<user>/projects/simplex_mind branch --show-current prints develop.
      develop
      <user>@<host>:~/projects/simplex_mind$ 
      
      ```
- [ ] `git -C /home/<user>/projects/simplex_mind log --oneline -1 -- scripts/statusline.sh` prints a line starting `bb70405`.

      **Evidence:**
      ```
      <user>@<host>:~/projects/simplex_mind$ git -C /home/<user>/projects/simplex_mind log --oneline -1 -- scripts/statusline.sh prints a line starting bb70405.
      6f1371a (HEAD -> develop, origin/develop) Merge origin/develop into develop on D4: keeps the SIMP-D4-007 statusline commits (SIMP-D4-011)
      <user>@<host>:~/projects/simplex_mind$ 
      
      ```

---

## A. The countdowns

- [x] **A1. The live statusline matches the repo copy.**
      ```
      cd /home/<user>/projects/simplex_mind && diff scripts/statusline.sh ~/.claude/statusline.sh && echo SAME
      ```
      Pass: `SAME`.
      Fail: diff lines are printed.

- [x] **A2. BLOCK reads hours:minutes, WEEK reads days and hours.**
      Look at the bottom two lines of the Claude Code status bar (BLOCK and WEEK).
      Pass: BLOCK shows hours:minutes, WEEK shows days and hours while 24 h or more away (hours:minutes in its last day), e.g. `RESETS 1:07` (BLOCK) and `RESETS 5d 8h` (WEEK).
      Fail: `RESETS 1h` style (whole hours) or `?`.
      Expected — do not report: in the last 24 hours before the weekly reset, WEEK switches to hours:minutes.

---

## Known limits

- Not tested on macOS or Windows: the arithmetic is plain bash and unchanged elsewhere in the script.

## Dev command appendix

| Command | What it does |
|---|---|
| `diff scripts/statusline.sh ~/.claude/statusline.sh` | Compares the repo copy with the copy Claude Code runs |
| `git log --oneline -1 -- scripts/statusline.sh` | Shows the last commit that changed the statusline |
