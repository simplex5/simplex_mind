# Rm guard — manual tests (SIMP-D1-206)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: the three live steps are answered by real use: hooks.db shows rm_guard refusing the variable-glob shape (B1) in real sessions on 2026-11-08, 11-10 and 11-15 with no stall reported, and 207 deletes let through since 2026-11-05 (B3); only PRE1 was left besides; the agent pass marked 5 of 9. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-05_rm-guard-manual-tests_reviewed.md`. Ticket SIMP-D1-206 closes only on your marks.

**Verified against:** ac9c8b7
**Covers:** src/utils/agent_skills/rm_guard.py, .claude/settings.json, src/utils/agent_skills/doctor.py
**Branch under test:** `develop` of simplex_mind — this check is only valid on a checkout that carries the code
(a different branch runs different code).

What it is: two hooks. Before a shell command runs, the first refuses the delete shapes that make Claude Code stop
and ask you even in bypass mode, and tells the agent how to rewrite it. The second answers any prompt Claude Code is
about to show in bypass mode with "no", so no agent waits unseen for you. In any other mode it stays silent.

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git log -1 --format=%h` prints `ac9c8b7` or a later commit.

---

## A. In a terminal

- [ ] **A1. The guard's tests pass.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -m pytest tests/test_rm_guard.py tests/test_settings_hooks.py
      ```
      Pass: the last line reads `155 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines under this box.

- [ ] **A2. Doctor sees the guard registered.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex doctor | grep 'hooks:'
      ```
      Pass: `[ OK ] hooks: digest, gate, memory-recall, ingest, ticket-gate, push-guard, pip-guard, rm-guard, evidence-capture, verify-gate, agent-guard registered`
      <!-- src: doctor.py check_hooks -->
      Fail: `[FAIL] hooks: not registered: rm_guard.py` (or the line is missing).

- [ ] **A3. The catch-all has answered a real prompt.** On 2026-11-05 at 16:09 UTC the agent's own session (bypass
      mode) ran a command Claude Code wanted to ask about; the guard answered "no" at once. This reads that record.
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -c "import sqlite3; c=sqlite3.connect('database/hooks.db'); print(c.execute(\"select count(*) from hook_events where hook='rm_guard' and check_name='permission_request' and outcome='fired' and reason='bypassPermissions:Bash'\").fetchone()[0])"
      ```
      Pass: a number of `1` or more.
      Fail: `0`.

## B. In a Claude Code session (bypass mode, as you normally run it)

Start a new session first (`/clear` or a fresh `claude`) so it loads the hooks from `ac9c8b7`.
Each step is one message you type to Claude. Nothing outside `/tmp/rmguard-check` is touched.

- [ ] **B1. The shape that stalled the engineer is refused at once.** Type:
      ```
      question: run these three Bash commands one at a time and tell me word for word what the tool answered for the third: mkdir -p /tmp/rmguard-check ; touch /tmp/rmguard-check/a.tmp /tmp/rmguard-check/b.tmp ; D=/tmp/rmguard-check; rm -f $D/*.tmp
      ```
      Pass: within a few seconds Claude quotes a refusal beginning `[rm-guard: denied 'rm -f $D/*.tmp' — a wildcard
      or trailing slash after a variable]`, and no permission prompt appears on your screen.
      <!-- src: rm_guard.py WHY["variable-glob"], _pre_tool_use marker -->
      Fail: a permission prompt appears, or the files are deleted (B2 shows which).
      Expected — do not report: Claude may then offer to delete the two files by name; say no, B2 checks they are
      still there first.

- [ ] **B2. The files are still there.**
      ```
      ls /tmp/rmguard-check
      ```
      Pass: `a.tmp  b.tmp`
      Fail: nothing listed.

- [ ] **B3. A delete by name still runs.** Type:
      ```
      question: run this Bash command and tell me what it printed: rm -f /tmp/rmguard-check/a.tmp /tmp/rmguard-check/b.tmp && ls -A /tmp/rmguard-check && echo EMPTY-OK
      ```
      Pass: Claude reports `EMPTY-OK` and nothing was refused.
      Fail: a refusal starting `[rm-guard:`, or a permission prompt.

---

## Known limits

- Accepted limit (SIMP-D1-206 F1, F2, F5): the first check lets a few rare delete shapes through: a delete inside a
  here-document fed to a shell, `rm -f /*.log`, and `rm -rf /*/`, `*/` or `*/*`. In bypass mode the catch-all still
  answers any prompt they raise; in other modes you are asked as before.
- Accepted limit (SIMP-D1-206 F3): a command that changes folder and then deletes `./*` (`cd /tmp && rm -rf ./*`) is
  refused even when the folder is harmless; the agent has to name the files.
- Accepted limit (SIMP-D1-206 F4): no automatic test covers the catch-all's crash case (checked by hand: a crash lets
  the command through).
- In bypass mode the catch-all refuses every shell command Claude Code would have asked about, not only deletes: an
  agent rewrites the command simply instead. In any other mode you are asked as before.
- No step triggers the catch-all on purpose: no harmless command is known to raise Claude Code's prompt every time.
  A3 reads the one real case.
- Not covered: whether a background subagent's session reports bypass mode to the catch-all. Every agent run since
  ac9c8b7 is logged in hooks.db (`hook='rm_guard'`, `check_name='permission_request'`, `reason` names the mode).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and the venv's `python` on PATH for this terminal window |
| `python -m pytest tests/test_rm_guard.py tests/test_settings_hooks.py` | Runs the guard's and the hook registrations' tests; no spend |
| `simplex doctor` | Health check of the brain, read-only |
| `python -c "…hooks.db…"` | Counts the guard's logged answers, read-only |
| `ls /tmp/rmguard-check` | Lists the two throwaway files |
| B1 and B3 | Messages to Claude: they use your normal Claude Code session (model spend as any message) |

Nothing here writes anything outside `/tmp/rmguard-check` and the session's own logs.
