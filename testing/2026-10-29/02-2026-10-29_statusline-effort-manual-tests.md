# Statusline effort — manual tests (SIMP-L3-015)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-29_statusline-effort-manual-tests_reviewed.md`. Ticket SIMP-L3-015 closes only on your marks.

**Verified against:** 6b993d2776286359d7038974dbf0964ace85dab5
**Covers:** scripts/statusline.sh
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `6b993d2` or later.

---

## A. Effort level on line 1

- [ ] **A1. The live statusline Claude Code runs is the repo's copy.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && diff -q scripts/statusline.sh ~/.claude/statusline.sh && echo SAME
      ```
      Pass: `SAME`.
      Fail: `Files scripts/statusline.sh and ... differ` — the live copy was not updated. Paste the line under this box.

- [ ] **A2. A session at `xhigh` shows `(xhigh)` after the model name.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c 'import json; print(json.dumps({"model": {"display_name": "Opus 5.5"}, "version": "2.1.312", "effort": {"level": "xhigh"}}))' | bash scripts/statusline.sh | head -1 | sed 's/\x1b\[[0-9;]*m//g'
      ```
      Pass: the line starts `MODEL  Opus 5.5 (xhigh)   VERSION 2.1.312` <!-- src: scripts/statusline.sh L1_EFFORT, L1_LEFT -->.
      Fail: no `(xhigh)` after `Opus 5.5`. Paste the line under this box.
      Expected — do not report: the rest of the line (CONTEXT figures) shows zeros, since the test input carries no context data.

- [ ] **A3. With no effort field, nothing is added.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c 'import json; print(json.dumps({"model": {"display_name": "Opus 5.5"}, "version": "2.1.312"}))' | bash scripts/statusline.sh | head -1 | sed 's/\x1b\[[0-9;]*m//g'
      ```
      Pass: the line starts `MODEL  Opus 5.5   VERSION 2.1.312`, with no parentheses after the model <!-- src: scripts/statusline.sh L1_EFFORT -->.
      Fail: `()` or `(` anything `)` after `Opus 5.5`. Paste the line under this box.

- [ ] **A4. The statusline's own checks pass.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -m pytest tests/test_statusline.py
      ```
      Pass: `19 passed in` (the time varies).
      Fail: any `failed` or `error`. Paste the summary line under this box.

- [ ] **A5. In a running Claude Code session, the effort shown follows `/effort`.**
      Look at line 1 of the statusline in this Claude Code window, then type `/effort medium` and send any short message.
      Pass: line 1 showed `MODEL  Opus 5.5 (high)` (your setting is `effortLevel: high`) and after the message shows `(medium)`; `medium` is in white, `high` in green, `xhigh`/`max` in orange.
      Fail: no parentheses, or the level does not change. Write what you saw under this box, then `/effort high` to put it back.
      Expected — do not report: the statusline redraws only after the next message, not the moment `/effort` runs.

---

## Known limits

- Not tested on Windows or macOS: the same script runs there (Git Bash / bash 3.2); the change uses only `case` and `[[ -n ]]`, already used in the script.
- The effort shown is what Claude Code reports for the main session; subagents run at the effort in their own definition files and are not shown.
- Running A2 or A3 rewrites `/tmp/claude_session_state.json` with the test input until the real statusline redraws on your next message.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `diff -q scripts/statusline.sh ~/.claude/statusline.sh` | Compares the repo copy with the live copy |
| `python -c ... \| bash scripts/statusline.sh` | Renders the statusline from a small test input; no spend (the usage figures come from its cache or one free usage request) |
| `python -m pytest tests/test_statusline.py` | The statusline's own tests |
| `/effort medium` | Claude Code command that changes the session's effort level |

Nothing here writes anything unless a step says so.
