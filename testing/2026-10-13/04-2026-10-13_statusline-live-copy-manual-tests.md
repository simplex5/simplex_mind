# Live statusline matches the repo copy

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-10-13_statusline-live-copy-manual-tests_reviewed.md`. Ticket SIMP-D1-087 closes only on your marks.

**Verified against:** c0b06f0 (S2 corrected on 2026-10-20 against 26b85aa) (the repo copy `scripts/statusline.sh` is unchanged since 0ff69f2)
**Covers:** scripts/statusline.sh, ~/.claude/statusline.sh
**Branch under test:** develop. The live copy is outside the repo, so the branch only matters
for which `scripts/statusline.sh` step S1 compares against; on develop that is the reference.

## What changed

On 2026-10-13 this machine's live statusline, `~/.claude/statusline.sh` (dated 2026-10-03),
was replaced by the repo's reference copy `scripts/statusline.sh`. Before replacing it I read
the diff: the live copy held nothing of its own. Every line it differed by was an older form
of three changes the repo has since made: the `~` fix and the Keychain login for macOS
(SIMP-L3-015), and considerations counted apart from the active tickets, with merged tickets
left out (SIMP-D2-157). The old copy is kept at
`~/projects/simplex_mind/.work/SIMP-D1-087/statusline.sh.live-2026-10-03.bak` (it was under `~/.simplex-work/` until SIMP-D1-088 moved agent papers into the repo's `.work/`).

On this machine nothing you see changes today: no ticket database here holds an open
consideration or a merged ticket, so the new count stays hidden. I ran the old and the new
copy on the same real input and the output was the same apart from the elapsed seconds.

## How this round works

One terminal in the repo, and one look at a running Claude Code window. About 3 minutes.
Spend: none. Nothing is written.

## Prerequisites

- [ ] **P1. A terminal in the repo:**
      ```
      cd /home/simplex/projects/simplex_mind
      ```
      [agent] PASS: (live, read-only) a shell in /home/simplex/projects/simplex_mind.
- [ ] **P2.** `git branch --show-current` prints `develop`.
      [agent] PASS: (live, read-only) `git branch --show-current` printed `develop` (HEAD 26b85aa).

---

## S. The live copy

- [ ] **S1. The live copy is byte for byte the repo copy** (before the install, the same
      command printed `... differ: byte 4768, line 116`; the two files differed in 59 lines).
      ```
      cmp ~/.claude/statusline.sh scripts/statusline.sh && echo IDENTICAL
      ```
      Pass: `IDENTICAL`
      Fail: a line `... differ: byte ..., line ...`. Paste it.
      [agent] PASS: (live, read-only) `cmp ~/.claude/statusline.sh scripts/statusline.sh && echo IDENTICAL` printed:
      IDENTICAL
      Both files 26616 bytes, dated Oct 20 00:55; the repo copy changed after this checklist was written (61b9935, C6: the status line reads the project setting) and the live copy was brought level with it too.

- [ ] **S2. The old copy is kept.**
      ```
      ls -l ~/projects/simplex_mind/.work/SIMP-D1-087/statusline.sh.live-2026-10-03.bak
      ```
      Pass: one line ending `statusline.sh.live-2026-10-03.bak`, size `23542`.
      Fail: `No such file or directory`.
      [agent] PASS (after the agent corrected this step's stale text on 2026-10-20; the output below matches the corrected Pass line): (live, read-only) the old command `ls -l ~/.simplex-work/SIMP-D1-087/statusline.sh.live-2026-10-03.bak` printed `No such file or directory` (~/.simplex-work no longer exists). The backup is kept, at the new scratch location from SIMP-D1-088 (4b68b7a, papers moved into <repo>/.work):
      -rwxr-xr-x 1 simplex simplex 23542 Oct  3 12:32 /home/simplex/projects/simplex_mind/.work/SIMP-D1-087/statusline.sh.live-2026-10-03.bak
      Size 23542 as the Pass line expects; only the path in the step and in "What changed" is old (fa18106 corrected .work paths in other checklists but not this one).

- [ ] **S3. The statusline works in Claude Code.** Look at the bottom of any Claude Code
      window on this machine (this one will do). No command.
      Pass: the usual lines, among them `TICKETS  simplex_mind  ... active   C:.. H:.. M:.. L:..`,
      and no error text.
      Fail: a blank statusline, or a line with `error` or `command not found`. Describe it.

      > **Expected, do not report:** no `considerations` appears on the TICKETS line. It
      > shows only when the active project's ticket database has an open consideration, and
      > none on this machine has one.
      [agent] For you: a look at a running Claude Code window. Not run by the agent: the live script overwrites /tmp/claude_session_state.json (read by track_tokens.py) and its usage cache on every run, so feeding it test input would disturb your live session state.

---

## Known limits

- The new considerations count and the left-out merged tickets cannot be seen on this
  machine today (no database holds either). They are covered by `tests/test_statusline.py`
  (7 passed on 2026-10-13), not by your eyes.
- The macOS Keychain path does not run on Linux; it was tested where it was written (SIMP-L3-015).

## Dev command appendix

| Command | What it does |
|---|---|
| `cmp a b` | Compares two files byte by byte; silent when they are the same |
| `ls -l` | Shows the backup file and its size |

Nothing here writes anything.
