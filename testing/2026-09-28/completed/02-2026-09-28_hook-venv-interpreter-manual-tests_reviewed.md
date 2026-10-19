# Hook venv interpreter — manual tests (SIMP-L3-003)

> **Waived by the user, 2026-09-28:** "we don't need to do the checklist its fine". No step below was run or ticked by the user; every box is left as it was. The tickets were closed that day on this waiver (agent-side checks only: pytest and a fresh-clone bootstrap on macOS). Archived 2026-10-19 (SIMP-L3-047).

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-09-28_hook-venv-interpreter-manual-tests_reviewed.md`. Ticket SIMP-L3-003 closes only on your marks.

**Verified against:** 4736f45b37b4f9f2f806a2ad475c5904bbe8cb61 (dirty)
**Covers:** .claude/settings.json, tests/test_settings_hooks.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A macOS terminal in `/Users/<user>/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /Users/<user>/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: prefix commands with `! ` and use
      `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git log --oneline -1` shows the SIMP-L3-003 commit or later.

---

## A. The hooks use the venv's python

- [ ] **A1. Every hook command prefers the venv.**
      ```
      grep -c 'venv/bin/python' .claude/settings.json
      ```
      Pass: `9` (one per registered hook). <!-- src: .claude/settings.json hooks -->
      Fail: `0` — the hooks still call bare `python3`. Paste the number under this box.

- [ ] **A2. The Stop-hook ingest (the one that crashed) runs cleanly, exactly as Claude Code invokes it.**
      ```
      C=$(python -c 'import json;d=json.load(open(".claude/settings.json"));print(next(h["command"] for g in d["hooks"]["Stop"] for h in g["hooks"] if "conversation_ingest" in h["command"]))')
      CLAUDE_PROJECT_DIR=$PWD sh -c "$C" < /dev/null; echo "exit=$?"
      ```
      Pass: the only output is `exit=0`.
      Fail: `ModuleNotFoundError: No module named 'yaml'` — that is the original error you saw.
      Paste the output under this box.

## B. The symptom you reported

- [ ] **B1. No module error after a response in a fresh session.**
      Quit Claude Code, start it again in `/Users/<user>/projects/simplex_mind`, and send any
      short message (e.g. `question: hi`).
      Pass: the response finishes with no `Stop hook error` / `ModuleNotFoundError` line under it.
      Fail: a hook error line mentioning `yaml` or `No module named` appears. Paste it here.

## C. Regression test

- [ ] **C1. The new test passes.**
      ```
      python -m pytest tests/test_settings_hooks.py
      ```
      Pass: the summary line reads `3 passed in`.
      Fail: any `failed` count. Paste the summary line under this box.

---

## Known limits

- Only the macOS/Linux branch of each hook changed. The Windows branch still runs `py`, which does not use the venv either; that machine was not tested here.
- A machine without `venv/bin/python` falls back to `python3`. That is the old behavior, so such a machine can still hit the module error until its venv exists (`doctor` warns `no venv directory`).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts the venv's `python` and `simplex` on PATH for this terminal window |
| `grep -c … .claude/settings.json` | Counts hook commands that reference the venv (read-only) |
| `sh -c "$C"` | Runs the ingest hook once; appends this machine's new transcript lines to `database/conversation_history.db` (same as every Stop hook) |
| `python -m pytest tests/test_settings_hooks.py` | Runs the 3 hook-interpreter tests (read-only, no spend) |

Nothing here writes anything except A2's normal transcript ingest.
