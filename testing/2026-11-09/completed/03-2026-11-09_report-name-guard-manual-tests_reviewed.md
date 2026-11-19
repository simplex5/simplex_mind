# Report name guard — manual tests (SIMP-D1-196)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: only the terminal prerequisites PRE1 and PRE3 were left; the agent pass marked 8 of 10. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-11-09_report-name-guard-manual-tests_reviewed.md`. Ticket SIMP-D1-196 closes only on your marks.

**Verified against:** 3e01552210e8683a168a32bbe4620b6645585cf6
**Covers:** src/utils/agent_skills/agent_guard.py, tests/test_agent_guard.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: Claude Code refuses a subagent's Write of a `.md` file whose name starts with
`report`, `summary`, `findings` or `analysis`, and the report is lost into the agent's reply. The
agent guard now refuses such a launch before the agent runs, and names a safe file name
(`out-<name>`). Each step below feeds the guard a hook payload directly, the way Claude Code
does, so no agent and no model call is involved.

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `3e01552` or later.

---

## A. The guard on a launch and on a write

- [ ] **A1. The guard's own tests pass.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -m pytest tests/test_agent_guard.py
      ```
      Pass: the last line reads `161 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines under this box.

- [ ] **A2. The SIMP-D1-196 case: a brief that names `report-scribe.md` refuses the launch.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-196/check && mkdir -p "$D"
      printf 'Brief for the scribe.\nReport file: `%s/report-scribe.md`\n' "$D" > "$D/brief-scribe.md"
      printf '{"session_id":"checklist-SIMP-D1-196","tool_name":"Agent","tool_input":{"subagent_type":"scribe","description":"SIMP-D1-196 check","prompt":"Brief: %s/brief-scribe.md. Read it first."}}' "$D" | python src/utils/agent_skills/agent_guard.py
      ```
      Pass: one JSON line holding `[agent-guard: refused launch of 'scribe': report-name]`,
      `"permissionDecision": "deny"`, and the message
      `the report file '/home/simplex/projects/simplex_mind/.work/SIMP-D1-196/check/report-scribe.md' named in the brief file /home/simplex/projects/simplex_mind/.work/SIMP-D1-196/check/brief-scribe.md has a name Claude Code refuses`
      followed by `Name it '/home/simplex/projects/simplex_mind/.work/SIMP-D1-196/check/out-report-scribe.md' instead (in the brief too), then launch 'scribe' again.`
      <!-- src: agent_guard.py decide_launch (report-name message), main (marker) -->
      Fail: nothing printed (the launch would have gone through), or a different reason in the marker.
      Also read the message as the agent would: say under this box whether it tells you clearly what to rename.

- [ ] **A3. The same brief with a safe name launches.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-196/check && mkdir -p "$D"
      printf 'Brief for the scribe.\nReport file: `%s/piece-1-report.md`\n' "$D" > "$D/brief-scribe.md"
      OUT=$(printf '{"session_id":"checklist-SIMP-D1-196","tool_name":"Agent","tool_input":{"subagent_type":"scribe","description":"SIMP-D1-196 check","prompt":"Brief: %s/brief-scribe.md. Read it first."}}' "$D" | python src/utils/agent_skills/agent_guard.py); [ -z "$OUT" ] && echo ALLOWED || echo "REFUSED: $OUT"
      ```
      Pass: `ALLOWED`.
      Fail: `REFUSED:` followed by the guard's JSON. Paste it under this box.

- [ ] **A4. A report that only quotes a refused name does not block the next launch.** The
      first version of the fix refused its own reviewer this way (finding F2): the reviewer's
      prompt named the build report, and the report quotes `analysis.md`.
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      grep -c "analysis.md" .work/SIMP-D1-196/build-report.md
      OUT=$(printf '{"session_id":"checklist-SIMP-D1-196","tool_name":"Agent","tool_input":{"subagent_type":"scribe","description":"SIMP-D1-196 check","prompt":"Report: /home/simplex/projects/simplex_mind/.work/SIMP-D1-196/build-report.md. Read it first."}}' | python src/utils/agent_skills/agent_guard.py); [ -z "$OUT" ] && echo ALLOWED || echo "REFUSED: $OUT"
      ```
      Pass: a number of 1 or more (the report does quote the name), then `ALLOWED`.
      Fail: `0` on the first line (the step no longer tests anything; say so), or `REFUSED:`.

- [ ] **A5. A subagent's Write to a refused name is refused, with the safe path.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      printf '{"session_id":"checklist-SIMP-D1-196","tool_name":"Write","agent_type":"scribe","tool_input":{"file_path":"/home/simplex/projects/simplex_mind/.work/SIMP-D1-196/check/report.md","content":"x"}}' | python src/utils/agent_skills/agent_guard.py
      ```
      Pass: one JSON line holding `[agent-guard: refused a write by 'scribe' to a report name Claude Code refuses]`
      and `Write it to '/home/simplex/projects/simplex_mind/.work/SIMP-D1-196/check/out-report.md' instead and name that path in your reply.`
      <!-- src: agent_guard.py main (Write report-name branch) -->
      Fail: nothing printed, or the marker says `outside the scratch folder`.
      Expected, do not report: Claude Code may refuse this Write itself before the guard ever
      sees it, so in a real session you might only see Claude Code's own message. The launch check
      (A2) is the one that matters.

- [ ] **A6. The main session's own Write of the same name is untouched.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      OUT=$(printf '{"session_id":"checklist-SIMP-D1-196","tool_name":"Write","tool_input":{"file_path":"/home/simplex/projects/simplex_mind/.work/SIMP-D1-196/check/report.md","content":"x"}}' | python src/utils/agent_skills/agent_guard.py); [ -z "$OUT" ] && echo ALLOWED || echo "REFUSED: $OUT"
      ```
      Pass: `ALLOWED` (no `agent_type` in the payload means the main session, which Claude Code lets write any name).
      Fail: `REFUSED:`.

- [ ] **A7. The refused launches are in the launch log.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex agents --session checklist-SIMP-D1-196 --refused
      ```
      Pass: at least one row for `scribe`, refused, with reason `report-name` (from A2).
      Fail: no row, or `simplex agents` reports an error. Paste the output under this box.

---

## Known limits

- Accepted limit (SIMP-D1-196 F4): a brief whose report line mentions a refused name, even as a warning, is refused; the refusal names the file and the safe name, so reword the line.
- Accepted limit (SIMP-D1-196 F5): a refused name written with markdown or punctuation right after it (`**report.md**`, `report.md?`) is not caught at launch; Claude Code's own refusal still applies then.
- Accepted limit (SIMP-D1-196 F6): a launch prompt that mentions a refused `.md` name anywhere, even in passing, is refused; reword the prompt.
- Accepted limit (SIMP-D1-196 F7): only a brief named in the prompt itself is opened; a brief named only in the description, or inside another brief, is not checked.
- Not covered: a real agent launch in a Claude session (A2 to A6 feed the guard the payload Claude Code would send, which is the same code path, but not Claude Code's own handling of the refusal).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `python` and `simplex` from the venv on PATH for this terminal window |
| `python -m pytest tests/test_agent_guard.py` | Runs the guard's tests (no spend) |
| `printf '{...}' \| python src/utils/agent_skills/agent_guard.py` | Feeds the guard one hook payload; prints JSON only when it refuses (no spend) |
| `simplex agents --session checklist-SIMP-D1-196 --refused` | Lists the launches the guard refused for this checklist's session id |

A2 to A6 write one row each to `database/hooks.db` (launch log and hook events) under the session id
`checklist-SIMP-D1-196`, and A2/A3 write `brief-scribe.md` in `.work/SIMP-D1-196/check/` (git ignores it).
Nothing else is written.
