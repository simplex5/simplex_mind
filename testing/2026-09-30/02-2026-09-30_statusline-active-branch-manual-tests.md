# Statusline shows the active branch — manual tests (SIMP-L3-013)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-09-30_statusline-active-branch-manual-tests_reviewed.md`. Ticket SIMP-L3-013 closes only on your marks.

**Verified against:** `~/.claude/statusline.sh` sha256 `637fa20e8065…` (user config outside any repo; check with
`shasum -a 256 ~/.claude/statusline.sh` — the first 12 characters must match)
**Covers:** ~/.claude/statusline.sh (line 1)
**Branch under test:** any — the statusline reads whichever simplex_mind branch is checked out, so it applies on every branch.

## Prerequisites

- [ ] A Claude Code session open in `~/projects/simplex_mind` (the statusline is the block under the prompt box).

---

## A. Branch at the front of line 1

- [ ] **A1. Line 1 starts with the branch and its project.**
      Look at the first statusline line in your current session (no command needed).
      Pass: it **starts** with `⎇ cad ▸ project cad` (bold magenta), then the model name and folder.
      <!-- src: statusline.sh line-1 block, SIMP-L3-013 -->
      Fail: the line starts with the model name, or `⎇` appears only at the end.

- [ ] **A2. It follows a branch switch.** In a Terminal (not Claude):
      ```
      cd ~/projects/simplex_mind && git checkout avionics-software
      ```
      Pass: within a few seconds (on the next statusline refresh) line 1 starts with
      `⎇ avionics-software ▸ project avionics-software`, and line 3 reads `TICKETS  avionics-software  1 active`.
      Fail: it still says `cad`.
      Then switch back so nothing else changes:
      ```
      git checkout cad
      ```
      Pass: line 1 returns to `⎇ cad ▸ project cad`.
      Expected — do not report: Claude may show a `[branch-drift: …]` notice on your next prompt after A2;
      that is simplex_mind noticing the switch, not a statusline fault.

- [ ] **A3. Run by hand (same as Claude Code does).** In a Terminal:
      ```
      echo '{"model":{"display_name":"Opus 5.5"},"workspace":{"current_dir":"'$HOME'/projects/avionics-software"}}' | bash ~/.claude/statusline.sh | head -1
      ```
      Pass: the line contains `⎇ cad ▸ project cad` and `repo avionics-software:main`.
      Fail: no `repo avionics-software:main` segment.

---

## Known limits

- The branch shown is simplex_mind's. A project repo's own branch appears only when Claude's working
  folder is inside that repo (the `repo name:branch` segment).
- On `master`/`develop` it reads `▸ no project (brain)` — expected, those branches activate no project.

## Dev command appendix

| Command | What it does |
|---|---|
| `git checkout avionics-software` / `git checkout cad` | Switches simplex_mind's branch (A2 only; switch back) |
| `echo '{…}' \| bash ~/.claude/statusline.sh` | Renders the statusline by hand; changes nothing |
| `shasum -a 256 ~/.claude/statusline.sh` | Confirms you test the file this checklist was written against |

Nothing here writes anything except the branch switch in A2, which A2 undoes.
