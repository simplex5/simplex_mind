# Checklist agent pass — manual tests (SIMP-D1-110)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-20_checklist-agent-pass-manual-tests_reviewed.md`. Ticket SIMP-D1-110 closes only on your marks.

**Verified against:** 8acd59e01e085fb550e2e1a1da813d1b28f61052 (step C2's grep corrected on 2026-10-20)
**Covers:** src/utils/agent_skills/checklist_marks.py, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/checklist_audit.py, src/utils/agent_skills/checklist_new.py, .claude/skills/checklist-pass
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: after a checklist is written, the agent now runs it first and puts its results only into the
dashboard's checklist runner, so you never have to remind it.
- `simplex checklist marks <results.json>` sends an agent pass's results to the runner as marks, for any
  project's checklist. It never writes over your own marks.
- The `checklist-pass` skill holds the whole procedure. CLAUDE.md and AGENTS.md (rule 4 of "User-Facing Changes
  Ship With a Checklist") require it before a checklist reaches you.
- Agent text can no longer sit inside a checklist file unnoticed:
  - `simplex checklist marks` refuses such a file;
  - the commit guard refuses such a line;
  - `simplex checklist audit` and the session digest flag it.

## Prerequisites

- [x] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.

      **Seen:**
      ```
      [agent] PASS: the agent ran every command through the venv's own paths (venv/bin/python, venv/bin/simplex), so no activation was needed for its run.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: develop
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `bf606bd` or later.

      **Seen:**
      ```
      [agent] PASS: Already up to date. (develop at 8acd59e)
      ```

---

## A. The tests

- [x] **A1. The tests of the command, the guard, the audit and the scaffold line pass.**
      ```
      python -m pytest tests/test_checklist_marks.py tests/test_commit_guard.py tests/test_checklist_audit.py tests/test_cli.py tests/test_review_workflow.py
      ```
      Pass: the last line reads `168 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.

      **Seen:**
      ```
      [agent] PASS: 168 passed in 5.25s
      ```

## B. The rule is written down (read-only)

- [x] **B1. The skill exists and both instruction files require the pass.**
      ```
      ls .claude/skills/checklist-pass; grep -c "simplex checklist marks" CLAUDE.md AGENTS.md
      ```
      Pass: `SKILL.md  make_brain_sandbox.sh  verifier-brief.md` (in any layout), then `CLAUDE.md:2` and
      `AGENTS.md:1`, or higher counts.
      Fail: `No such file or directory`, or a count of `0`.

      **Seen:**
      ```
      [agent] PASS: make_brain_sandbox.sh  SKILL.md  verifier-brief.md, then AGENTS.md:1 and CLAUDE.md:2
      ```

- [x] **B2. A new checklist's scaffold names the pass.**
      ```
      grep -c "Then the agent pass: load the checklist-pass skill" src/utils/agent_skills/checklist_new.py
      ```
      Pass: `1`. <!-- src: checklist_new.py main, the last Next line -->
      Fail: `0`.

      **Seen:**
      ```
      [agent] PASS: 1
      ```

## C. The command, on this checklist (read-only: `--dry-run` sends nothing)

- [x] **C1. A dry run reads the runner and sends nothing.**
      ```
      printf '{"checklist": "%s/testing/2026-10-20/02-2026-10-20_checklist-agent-pass-manual-tests.md", "steps": {}}\n' "$PWD" > /tmp/marks-dry.json; simplex checklist marks /tmp/marks-dry.json --dry-run; echo "exit=$?"; rm -f /tmp/marks-dry.json
      ```
      Pass: a line starting `DRY RUN 02-2026-10-20_checklist-agent-pass-manual-tests.md (simplex_mind): sent pass 0,
      fail 0, notes 0;` and ending `the runner holds M of S steps marked` (M is how many steps the agent's pass has
      marked, S the number of steps), then `exit=0`. <!-- src: checklist_marks.py summary_line -->
      Fail: an `ERROR` line, or `exit=1`.

      **Seen:**
      ```
      [agent] PASS: DRY RUN 02-2026-10-20_checklist-agent-pass-manual-tests.md (simplex_mind): sent pass 0, fail 0, notes 0; kept 0 user mark(s); 14 step(s) not sent by this pass; the runner holds 0 of 14 steps marked, then exit=0 (run before this pass's marks were sent, so M was 0 then)
      ```

- [x] **C2. The agent's results are in the runner, not in this file.** Open this checklist in the dashboard's
      Checklists page (start the dashboard with `simplex-dashboard` if it is not running).
      Pass:
      - the header reads `M OF S MARKED`, with the M from C1;
      - the steps the agent ran show its `[agent] …` evidence in their Seen box;
      - `grep -c "^\s*\[agent\]" testing/2026-10-20/02-2026-10-20_checklist-agent-pass-manual-tests.md` prints `0`
        (no line starts with agent text; the file quotes `[agent]` inside its own commands, which is fine).

      Fail: `0 OF S MARKED`, or a number above `0` from the grep.

      **Seen:**
      ```
      [agent] For you: the look of the page is yours. Checked headless (Chrome 1440x900, port 4317) after the marks were sent: the header read 13 OF 14 MARKED (FAILED 0, PASSED 13), matching the command's 'the runner holds 13 of 14 steps marked'; grep -c "^\s*\[agent\]" on the file printed 0. This step's text was corrected (the first grep counted [agent] quoted inside commands).
      ```

## D. The guards refuse for real (in a throwaway copy, so the real repo cannot be touched)

These steps use a fresh clone under `/tmp/pass-check` with copies of your `projects.yaml` and
`database/config.json`. Nothing in `/home/simplex/projects/simplex_mind` changes.

- [x] **D1. Make the throwaway copy and a checklist with an agent line in it.**
      ```
      rm -rf /tmp/pass-check && git clone -q /home/simplex/projects/simplex_mind /tmp/pass-check && cd /tmp/pass-check && git checkout -q develop && cp /home/simplex/projects/simplex_mind/projects.yaml . && cp /home/simplex/projects/simplex_mind/database/config.json database/ && mkdir -p testing/2026-01-01 && printf '%s\n' '# Pass check' '' '- [ ] **A1. A step.**' '      [agent] PASS: seen' > testing/2026-01-01/01-2026-01-01_pass-check-manual-tests.md && H0=$(git rev-parse --short HEAD) && echo "copy ready at $H0"
      ```
      Pass: `copy ready at bf606bd` (or a later commit).
      Fail: any error. Paste it.

      **Seen:**
      ```
      [agent] PASS: copy ready at 8acd59e
      ```

- [x] **D2. The command refuses a checklist that holds agent text.** Same terminal.
      ```
      printf '{"checklist": "/tmp/pass-check/testing/2026-01-01/01-2026-01-01_pass-check-manual-tests.md", "steps": {"A1": {"state": "pass", "seen": "[agent] PASS: seen"}}}\n' > /tmp/pass-check-results.json; /home/simplex/projects/simplex_mind/venv/bin/python src/utils/agent_skills/checklist_marks.py /tmp/pass-check-results.json; echo "exit=$?"
      ```
      Pass: `ERROR /tmp/pass-check/testing/2026-01-01/01-2026-01-01_pass-check-manual-tests.md:4 holds agent evidence;
      evidence goes only into the runner's marks: remove it from the file first`, then `exit=1`.
      <!-- src: checklist_marks.py agent_lines -->
      Fail: an `OK` line, or `exit=0`.

      **Seen:**
      ```
      [agent] PASS: ERROR /tmp/pass-check/testing/2026-01-01/01-2026-01-01_pass-check-manual-tests.md:4 holds agent evidence; evidence goes only into the runner's marks: remove it from the file first, then exit=1
      ```

- [x] **D3. The commit guard refuses the agent line.** Same terminal.
      ```
      /home/simplex/projects/simplex_mind/venv/bin/python src/utils/agent_skills/git_commit.py commit --paths testing/2026-01-01/01-2026-01-01_pass-check-manual-tests.md -m "pass check" 2>&1 | grep -E 'REFUSED|Committed'; echo "head unchanged: $([ "$(git rev-parse --short HEAD)" = "$H0" ] && echo yes || echo NO)"
      ```
      Pass: `[git_commit] REFUSED agent evidence:
      testing/2026-01-01/01-2026-01-01_pass-check-manual-tests.md:4 - [agent] text belongs in the runner's marks
      (simplex checklist marks), not in the checklist`, then
      `head unchanged: yes`. <!-- src: git_commit.py _commit_guard -->
      Fail: a `Committed` line, or `head unchanged: NO`.

      **Seen:**
      ```
      [agent] PASS: REFUSED agent evidence: testing/2026-01-01/01-2026-01-01_pass-check-manual-tests.md:4 - [agent] text belongs in the runner's marks (simplex checklist marks), not in the checklist, then head unchanged: yes
      ```

- [x] **D4. The audit flags it.** Same terminal.
      ```
      /home/simplex/projects/simplex_mind/venv/bin/python src/utils/agent_skills/checklist_audit.py | grep "agent evidence"
      ```
      Pass: two lines. The summary line ends `agent evidence: 1`. Then
      `    WARN agent evidence in the file: L4 - move it to the runner (simplex checklist marks) and remove it`.
      <!-- src: checklist_audit.py render -->
      Fail: no output, or `agent evidence: 0`.
      Expected, do not report: the summary's other counts (pending, header errors) are the copy's whole testing
      tree, so they are larger than 1.

      **Seen:**
      ```
      [agent] PASS: summary line ending agent evidence: 1 (pending: 22 ... in the copy), then     WARN agent evidence in the file: L4 - move it to the runner (simplex checklist marks) and remove it
      ```

- [x] **D5. Remove the throwaway copy.**
      ```
      cd /home/simplex/projects/simplex_mind && rm -rf /tmp/pass-check /tmp/pass-check-results.json && echo removed
      ```
      Pass: `removed`.

      **Seen:**
      ```
      [agent] PASS: removed
      ```

## E. The sandbox stays off the live brain (read-only)

- [x] **E1. The sandbox script refuses a folder inside the live brain and creates nothing.**
      ```
      bash .claude/skills/checklist-pass/make_brain_sandbox.sh 1 src/x-sandbox-check; ls src/x-sandbox-check
      ```
      Pass: `ERROR root /home/simplex/projects/simplex_mind/src/x-sandbox-check is inside the live brain; use
      /home/simplex/projects/simplex_mind/.work/<TICKET-ID>/sandbox or a folder outside it`, then
      `ls: cannot access 'src/x-sandbox-check': No such file or directory`.
      <!-- src: make_brain_sandbox.sh, the root check -->
      Fail: `sandbox 1 ready`, or a listing.

      **Seen:**
      ```
      [agent] PASS: ERROR root /home/simplex/projects/simplex_mind/src/x-sandbox-check is inside the live brain; use /home/simplex/projects/simplex_mind/.work/<TICKET-ID>/sandbox or a folder outside it, then ls: cannot access 'src/x-sandbox-check': No such file or directory
      ```

---

## Known limits

- Accepted limit (SIMP-D1-110 F1): Running the agent pass again on a checklist you already started marking can overwrite the state you set on steps that hold agent evidence; the procedure says not to re-run it then
- Accepted limit (SIMP-D1-110 F2): If the dashboard is slow to answer, the same marks can be written twice (through the server and to its file); the content is identical
- Accepted limit (SIMP-D1-110 F3): Agent text committed into a project's own checklist with plain git is not refused; simplex checklist audit and the session digest still flag it
- Accepted limit (SIMP-D1-110 F8): A checklist step that writes a test file containing a line starting with [agent] makes both the marks command and the commit guard refuse; write that line with printf instead
- Accepted limit (SIMP-D1-110 F9): If the dashboard answers slowly or runs on a different port than SIMPLEX_DASHBOARD_PORT, the command writes the marks file directly and may report success while the running server keeps its own copy; start the dashboard on its usual port
- Accepted limit (SIMP-D1-110 F12): On a project's brain branch, a checklist sandbox still routes untargeted ticket and memory writes to that project's live folder; the sandbox script now warns and names the project, and the procedure says to copy the project in first
- Accepted limit (SIMP-D1-110 F15): On a machine whose git config turns rename detection off, moving a checklist that still holds old agent lines is refused by the commit guard; git detects renames by default, and no filed checklist holds such lines
- Not covered here: a full agent pass with subagents (the skill's procedure). Its first real use is the agent pass
  of this checklist, whose marks you see in C2. The dashboard's own `tools/checklist-pass/apply_marks.py` still
  exists for the dashboard's checklists.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `python -m pytest <files>` | Runs the named test files; writes nothing outside temp folders |
| `simplex checklist marks <results.json> --dry-run` | Reads the runner's marks and prints what would be sent; sends nothing |
| `simplex-dashboard` | Starts the dashboard (C2) |
| `git clone … /tmp/pass-check` | A throwaway copy for D1-D5; D5 removes it |
| `checklist_marks.py`, `git_commit.py commit`, `checklist_audit.py` in the copy | The refusals and the warning, against the copy only |
| `make_brain_sandbox.sh 1 src/x-sandbox-check` | The sandbox script's refusal (E1); it creates nothing |

Nothing here writes anything unless a step says so.
