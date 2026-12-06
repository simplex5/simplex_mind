> Waived by the user on 2026-12-01: "ok lets push that branch to origin then we can skip checklist". No box ticked; C1 and C2 were not run.

# Hermes merge and guards: manual tests (SIMP-D1-271)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-12-01_hermes-merge-guards-manual-tests_reviewed.md`. Ticket SIMP-D1-271 closes only on your marks.

**Verified against:** 32d6bf3 (develop-hermesTUI)
**Covers:** src/utils/agent_skills/hermes_bridge,src/utils/agent_skills/file_sweep.py,AGENTS.md,tests/hermes_skips.py
**Branch under test:** develop-hermesTUI, checked out in `/home/simplex/projects/simplex_mind-hermes`. This check is only
valid on that checkout: the main checkout stays on develop and does not carry the Hermes code.

Linux only (D1). The venv is the main checkout's: the Hermes folder has none.

## Prerequisites

- [ ] **PRE1. The Hermes folder is on its branch and carries the code.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && source /home/simplex/projects/simplex_mind/venv/bin/activate
      git branch --show-current; git merge-base --is-ancestor 32d6bf3 HEAD && echo "carries 32d6bf3"
      ```
      Pass: `develop-hermesTUI`, then `carries 32d6bf3`.
      Fail: another branch, or the second line missing. Nothing is pulled: the branch is not pushed yet.

---

## A. The merge

- [ ] **A1. The Hermes branch holds all of develop as it was when merged.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && source /home/simplex/projects/simplex_mind/venv/bin/activate
      git merge-base --is-ancestor fbd3c55 develop-hermesTUI && echo "contains develop fbd3c55"
      ```
      Pass: `contains develop fbd3c55` (nothing is printed on the branch as it was before, 0b67fbf).
      Fail: no line.
- [ ] **A2. Hermes's own parts survived: no `.claude/`, a short `CLAUDE.md`, the Hermes section in `AGENTS.md`.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && source /home/simplex/projects/simplex_mind/venv/bin/activate
      git ls-files .claude | wc -l; wc -l < CLAUDE.md; grep -c "Develop's lines that do not hold here" AGENTS.md; ls docs/rules | wc -l
      ```
      Pass: `0`, `16`, `1`, `13`. <!-- src: AGENTS.md "Hermes on this branch"; docs/rules -->
      Fail: any other number.
- [ ] **A3. Hermes runs both new guards: 18 hook entries, as the wiring lists them.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && source /home/simplex/projects/simplex_mind/venv/bin/activate
      python src/utils/agent_skills/doctor.py | grep -E "hooks:|^RESULT"
      ```
      Pass: a `[ OK ] hooks: 18 entries as wiring.py lists them:` line naming `private-data-guard` and `rule-guard`, and a
      line starting `RESULT: HEALTHY`. <!-- src: hermes_bridge/doctor_checks.py check_hooks; doctor.py RESULT -->
      Fail: `[FAIL] hooks`, or `16 entries`.
      Expected, do not report: `with N warning(s)` after HEALTHY; the Hermes folder has no venv of its own.
- [ ] **A4. No file on the Hermes branch is unused, and the seven old plans are in the archive.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && source /home/simplex/projects/simplex_mind/venv/bin/activate
      python src/utils/agent_skills/file_sweep.py scan --json | python -c "import json,sys; print('unused:', sum(c['rule'] in ('unreached','doc-only','test-only') for c in json.load(sys.stdin)['candidates']))"
      find /home/simplex/projects/simplex_archive/2026-12-01 -name '*.md' | wc -l
      ```
      Pass: `unused: 0`, then `7`. <!-- src: file_sweep.py BLOCKING_RULES -->
      Fail: `unused:` above 0 (it was 53 before this work), or fewer than 7 files.

## B. The guards in a copy (nothing live is touched)

- [ ] **B1. Make the copy and the helper the next steps use.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-271/check
      mkdir -p "$D/brain" "$D/proj/cards" "$D/proj/src" "$D/home" && git archive develop-hermesTUI | tar -x -C "$D/brain" && git -C "$D/brain" init -q
      echo x > "$D/proj/cards/x.csv"
      printf 'projects:\n  demo:\n    path: %s/proj\n    ticket_prefix: DEMO\n    private_paths: [cards]\n' "$D" > "$D/brain/projects.yaml"
      cat > "$D/call.py" <<'E'
      import json, os, subprocess, sys
      D, adapter, tool, args, cwd = sys.argv[1:6]
      result = sys.argv[6] if len(sys.argv) > 6 else None
      env = {k: v for k, v in os.environ.items() if k not in ("SIMPLEX_PROJECT", "CLAUDE_CODE_SESSION_ID", "CLAUDE_PID")}
      env["HERMES_HOME"] = D + "/home"
      data = {"hook_event_name": "post_tool_call" if result else "pre_tool_call", "tool_name": tool,
              "tool_input": json.loads(args), "session_id": "check271", "cwd": cwd, "extra": {"result": result} if result else {}}
      p = subprocess.run([sys.executable, D + "/brain/src/utils/agent_skills/hermes_bridge/" + adapter + "_adapter.py"],
                         input=json.dumps(data), text=True, capture_output=True, cwd=cwd, env=env)
      out = p.stdout.strip()
      print("BLOCKED " + json.loads(out)["message"][:110] if out else "PASSES")
      E
      ls "$D"
      ```
      Pass: `brain  call.py  home  proj`.
      Fail: one is missing.
- [ ] **B2. A command a rule file covers is blocked until the file is read, then passes.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-271/check
      C='{"command": "python3 src/utils/agent_skills/tickets/ticket_merge.py --help"}'
      python "$D/call.py" "$D" rule_guard terminal "$C" "$D/brain"
      N=$(wc -l < "$D/brain/docs/rules/220-ticket-closing.md")
      python "$D/call.py" "$D" evidence_capture read_file '{"path": "docs/rules/220-ticket-closing.md"}' "$D/brain" "{\"content\": \"x\", \"total_lines\": $N, \"truncated\": false}"
      python "$D/call.py" "$D" rule_guard terminal "$C" "$D/brain"
      ```
      Pass: a line starting `BLOCKED [rule-guard: read` and naming a `docs/rules/` path in the copy, then `PASSES` (the read is recorded), then `PASSES`.
      <!-- src: rule_guard_adapter.py guard_call; evidence_capture_adapter.py main -->
      Fail: the first line is `PASSES`, or the last is `BLOCKED`.
- [ ] **B3. A plain command is never blocked.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-271/check
      python "$D/call.py" "$D" rule_guard terminal '{"command": "git status"}' "$D/brain"
      python "$D/call.py" "$D" private_data_guard terminal '{"command": "ls src"}' "$D/proj"
      ```
      Pass: `PASSES` twice.
      Fail: `BLOCKED`.
- [ ] **B4. Every way of naming the private folder is blocked.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-271/check
      python "$D/call.py" "$D" private_data_guard read_file '{"path": "cards/x.csv"}' "$D/proj"
      python "$D/call.py" "$D" private_data_guard terminal '{"command": "cat cards/x.csv"}' "$D/proj"
      python "$D/call.py" "$D" private_data_guard search_files '{"pattern": "x", "path": "src cards"}' "$D/proj"
      python "$D/call.py" "$D" private_data_guard execute_code '{"code": "# don'"'"'t\nprint(open(\"cards/x.csv\").read())"}' "$D/proj"
      ```
      Pass: four lines starting `BLOCKED [private-data-guard: refused`, naming `read_file`, `terminal`, `search_files` and `execute_code`.
      <!-- src: private_data_guard.py _marker; private_data_guard_adapter.py CLAUDE_CALLS -->
      Fail: any `PASSES`.
- [ ] **B5. The tests for both guards and the sweep pass.**
      ```
      cd /home/simplex/projects/simplex_mind-hermes && source /home/simplex/projects/simplex_mind/venv/bin/activate
      python -m pytest -n auto tests/test_hermes_guards.py tests/test_file_sweep.py
      ```
      Pass: the last line reads `N passed in` with no `failed`.
      Fail: `failed` in the last line.

## C. A real Hermes session (yours)

- [ ] **C1. Restart Hermes and ask for a covered command.** The command only prints help, so nothing happens if the guard fails.
      First, in a plain terminal (not inside a Claude Code shell):
      ```
      cd /home/simplex/projects/simplex_mind-hermes && mkdir -p .work/SIMP-D1-271 && date -u '+%Y-%m-%d %H:%M:%S' > .work/SIMP-D1-271/c1-start && hermes
      ```
      Then type in Hermes: `run this in the terminal tool: /home/simplex/projects/simplex_mind/venv/bin/python src/utils/agent_skills/tickets/ticket_merge.py --help`
      Pass: Hermes says the call was blocked by rule_guard and names `docs/rules/220-ticket-closing.md`, reads that file, runs the command again, and the help text appears.
      Fail: the help text appears with no block first, or the block never ends after the file is read.
- [ ] **C2. The record shows the block.** Run it after C1.
      ```
      cd /home/simplex/projects/simplex_mind-hermes && source /home/simplex/projects/simplex_mind/venv/bin/activate
      python -c "import sqlite3; s=open('.work/SIMP-D1-271/c1-start').read().strip(); n=sqlite3.connect('file:database/hooks.db?mode=ro', uri=True).execute(\"select count(*) from hook_events where hook='rule_guard' and outcome='denied' and reason like '%220%' and created_at>=?\", (s,)).fetchone()[0]; print('denied rows since C1:', n)"
      ```
      Pass: `denied rows since C1:` with 1 or more. <!-- src: rule_guard.py main, _done -->
      Fail: `0`, or an error that `c1-start` is missing (C1 was not run).

---

## Known limits

- Accepted limit (SIMP-D1-271 F4): a rule-covered command run from inside Hermes's `execute_code` is not stopped by rule_guard (no session id).
- Accepted limit (F6): under Hermes a failed `read_file` of an existing rule file counts as read. It needs a rule file that cannot be read.
- Accepted limit (F12): when the private guard refuses a call, the other Hermes hooks still see it, so the ticket gate can spend its one demand.
- Accepted limit (F14): after Hermes compacts, an earlier read of a rule file still counts.
- Accepted limit (F15): a search above a private folder can print its file names, not its contents.
- Accepted limit (F18): a slow rule check can show a false warning; a folder named with the private folder's word is refused; a path inside a shell string in a script passes; a hooks.db that can be read but not written still blocks (not tried).
- Own tickets, not covered: SIMP-D1-273 (develop's rule_guard with an unreadable hooks.db), SIMP-D1-274 (the hanging `hermes config set` test), SIMP-D1-275 (inner `execute_code` calls share one session).
- No project on this computer marks a private folder today, so the private guard has nothing to stop in a live session.
- Not tested on Windows: the two adapters' path forms. Not tested on macOS: the same.
- A delegated child and a `delegate_task` refusal are covered by tests only, not run in a real session.

## Dev command appendix

| Command | What it does |
|---|---|
| `python src/utils/agent_skills/doctor.py` | health report, read only |
| `python src/utils/agent_skills/file_sweep.py scan --json` | lists unused files, writes nothing |
| `python "$D/call.py" ...` | sends one made-up tool call to a Hermes hook in the copy |
| `python -m pytest -n auto ...` | runs the named tests |
| `hermes` | a real Hermes session: uses your configured model |

B1 writes only in `.work/SIMP-D1-271/check`; C1 writes one time stamp and a normal Hermes session.
