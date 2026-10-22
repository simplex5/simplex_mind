# Claude Code 2.1.293 compatibility audit — manual tests (SIMP-L3-023)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-07_claude-code-2-1-293-audit-manual-tests_reviewed.md`. Ticket SIMP-L3-023 closes only on your marks.

**Verified against:** bacc963
**Covers:** src/utils/agent_skills/_common.py, src/utils/agent_skills/doctor.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: the brain records which Claude Code version its hooks and transcript reader
were last checked against. That was 2.1.291; `simplex doctor` warned because 2.1.293 is
installed. The check was re-run against 2.1.293, nothing the brain depends on had moved,
and the recorded version is now 2.1.293, so the warning is gone.

## Prerequisites

- [ ] A terminal in `/Users/blackstar/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /Users/blackstar/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `435b8a6` or later.

---

## A. Doctor no longer warns about the Claude Code version

- [ ] **A1. The installed Claude Code is 2.1.293.**
      ```
      claude --version
      ```
      Pass: `2.1.293 (Claude Code)`.
      Fail: a different number. If it is higher (for example `2.1.294`), Claude Code updated
      itself again and A2 will warn; that is expected, not a regression of this fix. Paste the
      line and stop here.

- [ ] **A2. Doctor's claude code line is OK and names 2.1.293 on both sides.**
      ```
      simplex doctor | grep "claude code"
      ```
      Pass: `[ OK ] claude code: verified against 2.1.293, installed 2.1.293`
      <!-- src: doctor.py check_claude_code_version -->
      Fail: `[WARN] claude code: verified against 2.1.291, installed 2.1.293 — newer than the last compatibility audit`
      (the old state, before this change). Paste the line under this box.
      Expected — do not report: doctor prints other lines (`subconscious audit: never run`,
      `memory sweep: never run`) and the overall `RESULT:` line ends `with 2 warning(s)`. Those
      two warnings predate this ticket; the grep hides them.

- [ ] **A3. The test suite passes, including the test that pins the recorded version.**
      ```
      venv/bin/python -m pytest tests/test_doctor.py
      ```
      Pass: a final line `N passed in …` with no `failed` in it.
      Fail: any `failed` or `error` in the final line. Paste it.

---

## Known limits

- The audit compared the 2.1.291 and 2.1.293 programs and checked one live 2.1.293 session
  on this Mac. Windows (D2) was not exercised; its transcript reader takes the same fields.
- New in 2.1.293 and deliberately left alone: the `PublishPlugin` tool (publishes a plugin
  folder to your organization's claude.ai library after you approve). It runs no shell or
  git command and edits no files, so neither the push guard nor the ticket gate covers it.
- The next Claude Code update brings the warning back until the check is re-run. That
  reminder is the point of the warning.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `claude --version` | Prints the installed Claude Code version; no spend |
| `simplex doctor` | Read-only health check of the brain |
| `venv/bin/python -m pytest tests/test_doctor.py` | Runs the doctor tests locally; no spend |

Nothing here writes anything unless a step says so.
