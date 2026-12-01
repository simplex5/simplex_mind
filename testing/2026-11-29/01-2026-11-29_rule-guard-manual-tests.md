# Rule guard — manual tests (SIMP-D2-223)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-29_rule-guard-manual-tests_reviewed.md`. Ticket SIMP-D2-223 closes only on your marks.

**Verified against:** 5a4598d50c696195aa268730054974cb8f507112
**Covers:** src/utils/agent_skills/rule_guard.py, src/utils/agent_skills/agent_guard.py, src/utils/agent_skills/evidence_capture.py, src/utils/agent_skills/doctor.py, CLAUDE.md, docs/rules
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What is under test: CLAUDE.md is now a short file whose Rule index names 12 rule files under
`docs/rules/`. The rule guard is a hook that refuses a command one of those files covers until
the file has been read, every time.

Sections A and B run in Git Bash on Windows. Section C runs inside a Claude Code session.
Section B feeds the hook made-up calls under a made-up session name; it writes a few log rows
for that name to `database/hooks.db` and changes nothing else.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `5a4598d` or later.

---

## A. The files and the health check

- [ ] **A1. The guard's own tests pass.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -m pytest tests/test_rule_guard.py
      ```
      Pass: the last line starts `123 passed in`. <!-- src: tests/test_rule_guard.py, counted by a run at 5a4598d -->
      Fail: any `failed` or `error` in the last line. Paste the last line under this box.

- [ ] **A2. Doctor finds every rule file.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex doctor | grep "rule index"
      ```
      Pass: `[ OK ] rule index: 12 rule files, 8 guarded`. <!-- src: doctor.py check_rule_index -->
      Fail: a `[WARN]` line, or no line at all. Paste what it printed.

- [ ] **A3. CLAUDE.md is short and carries the hard rule.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      [ "$(wc -c < CLAUDE.md)" -lt 30000 ] && echo SHORT || echo LONG
      grep -c "Hard rule: read the row's file whole" CLAUDE.md
      ls docs/rules | wc -l
      ```
      Pass: three lines: `SHORT`, `1`, `12`. <!-- src: CLAUDE.md "Rule index"; docs/rules/ -->
      Fail: `LONG`, `0`, or a count other than 12.

---

## B. The guard, fed made-up calls (Git Bash)

Each step prints `REFUSED` or `PASSES` for a call. `REFUSED` means the hook printed its refusal;
`PASSES` means it printed nothing, which is how a hook lets a call through.
`BROKEN` followed by text means the hook itself failed: paste the line.

- [ ] **B1. A ticket merge is refused while its rule file is unread.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-223/check && mkdir -p "$D"
      S="check223-$(date +%s)"; echo "$S" > "$D/S"; echo "S=$S"
      printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_merge.py A --into B --dry-run"}}' "$S" | python src/utils/agent_skills/rule_guard.py | grep -o "\[rule-guard: read [^]]* first\]"
      ```
      Pass: the last line is `[rule-guard: read docs/rules/220-ticket-closing.md first]`. <!-- src: rule_guard.py main, systemMessage -->
      Fail: no line after `S=...`. Write the S value here: ____

- [ ] **B2. It is refused again on the second try (no one-time warning).**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-223/check && S=$(cat "$D/S")
      for n in 1 2; do printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_merge.py A --into B --dry-run"}}' "$S" | python src/utils/agent_skills/rule_guard.py | grep -c "permissionDecision\": \"deny"; done
      ```
      Pass: two lines, `1` and `1`. <!-- src: rule_guard.py main: no demanded state, deny every time -->
      Fail: a `0` on either line.

- [ ] **B3. After the rule file is read whole, the same call passes.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-223/check && S=$(cat "$D/S")
      printf '{"session_id":"%s","tool_name":"Read","tool_input":{"file_path":"%s/docs/rules/220-ticket-closing.md"}}' "$S" "$(pwd -W)" | python src/utils/agent_skills/evidence_capture.py
      OUT=$(printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_merge.py A --into B --dry-run"}}' "$S" | python src/utils/agent_skills/rule_guard.py)
      case "$OUT" in "") echo "PASSES";; *deny*) echo "REFUSED";; *) echo "BROKEN: $OUT";; esac
      ```
      Pass: `PASSES`. Before this step the same call was refused (B2). <!-- src: evidence_capture.py _rule_read; rule_guard.py main -->
      Fail: `REFUSED`.

- [ ] **B4. A read of only part of the file does not count.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      S="check223p-$(date +%s)"
      printf '{"session_id":"%s","tool_name":"Read","tool_input":{"file_path":"%s/docs/rules/220-ticket-closing.md","limit":5}}' "$S" "$(pwd -W)" | python src/utils/agent_skills/evidence_capture.py
      OUT=$(printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_merge.py A --into B --dry-run"}}' "$S" | python src/utils/agent_skills/rule_guard.py)
      case "$OUT" in "") echo "PASSES";; *deny*) echo "REFUSED";; *) echo "BROKEN: $OUT";; esac
      ```
      Pass: `REFUSED`. <!-- src: evidence_capture.py _whole_read: a limit is not a whole read -->
      Fail: `PASSES`.

- [ ] **B5. A subagent's call is never refused; the main session's same call is.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      S="check223s-$(date +%s)"
      OUT=$(printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"venv/Scripts/simplex.exe project use demo"}}' "$S" | python src/utils/agent_skills/rule_guard.py); case "$OUT" in "") echo "main PASSES";; *deny*) echo "main REFUSED";; *) echo "main BROKEN: $OUT";; esac
      OUT=$(printf '{"session_id":"%s","agent_type":"scribe","tool_name":"Bash","tool_input":{"command":"venv/Scripts/simplex.exe project use demo"}}' "$S" | python src/utils/agent_skills/rule_guard.py); case "$OUT" in "") echo "subagent PASSES";; *deny*) echo "subagent REFUSED";; *) echo "subagent BROKEN: $OUT";; esac
      ```
      Pass: `main REFUSED` then `subagent PASSES`. Nothing is run: the hook only reads the command text. <!-- src: rule_guard.py main: agent_type skip; RULES 120 -->
      Fail: any other pair.

- [ ] **B6. Naming a guarded script, or quoting a guarded command, is not refused.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      S="check223n-$(date +%s)"
      OUT=$(printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"git add src/utils/agent_skills/tickets/ticket_merge.py"}}' "$S" | python src/utils/agent_skills/rule_guard.py); case "$OUT" in "") echo "git add PASSES";; *deny*) echo "git add REFUSED";; *) echo "git add BROKEN: $OUT";; esac
      OUT=$(printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"git commit -m \\"ran simplex memory retire 12\\""}}' "$S" | python src/utils/agent_skills/rule_guard.py); case "$OUT" in "") echo "quoted PASSES";; *deny*) echo "quoted REFUSED";; *) echo "quoted BROKEN: $OUT";; esac
      OUT=$(printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"venv/Scripts/simplex.exe memory retire 12 --reason x"}}' "$S" | python src/utils/agent_skills/rule_guard.py); case "$OUT" in "") echo "real PASSES";; *deny*) echo "real REFUSED";; *) echo "real BROKEN: $OUT";; esac
      ```
      Pass: `git add PASSES`, `quoted PASSES`, `real REFUSED`. <!-- src: rule_guard.py _script (a run only), quote stripping, RULES 310 -->
      Fail: any other three lines.

- [ ] **B7. Launching a builder agent and writing a checklist file are guarded too.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      S="check223a-$(date +%s)"
      printf '{"session_id":"%s","tool_name":"Agent","tool_input":{"subagent_type":"implementer-m","description":"x","prompt":"x"}}' "$S" | python src/utils/agent_skills/rule_guard.py | grep -o "\[rule-guard: read [^]]* first\]"
      printf '{"session_id":"%s","tool_name":"Write","tool_input":{"file_path":"testing/x-manual-tests.md","content":"x"}}' "$S" | python src/utils/agent_skills/rule_guard.py | grep -o "\[rule-guard: read [^]]* first\]"
      OUT=$(printf '{"session_id":"%s","tool_name":"Agent","tool_input":{"subagent_type":"scribe","description":"x","prompt":"x"}}' "$S" | python src/utils/agent_skills/rule_guard.py); case "$OUT" in "") echo "scribe PASSES";; *deny*) echo "scribe REFUSED";; *) echo "scribe BROKEN: $OUT";; esac
      ```
      Pass: `[rule-guard: read docs/rules/420-delegated-work.md first]`, then `[rule-guard: read docs/rules/410-checklists.md first]`, then `scribe PASSES`. Nothing is launched or written. <!-- src: rule_guard.py RULES 420, 410 -->
      Fail: a missing line, or `scribe REFUSED`.

- [ ] **B8. A guarded script run behind a wrapper is refused; the same wrapper around a mention is not.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      S="check223w-$(date +%s)"
      OUT=$(printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"timeout 300 venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_merge.py A --into B"}}' "$S" | python src/utils/agent_skills/rule_guard.py); case "$OUT" in "") echo "wrapped run PASSES";; *deny*) echo "wrapped run REFUSED";; *) echo "wrapped run BROKEN: $OUT";; esac
      OUT=$(printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"timeout 5 git add src/utils/agent_skills/tickets/ticket_merge.py"}}' "$S" | python src/utils/agent_skills/rule_guard.py); case "$OUT" in "") echo "wrapped mention PASSES";; *deny*) echo "wrapped mention REFUSED";; *) echo "wrapped mention BROKEN: $OUT";; esac
      ```
      Pass: `wrapped run REFUSED` then `wrapped mention PASSES`. Nothing is run. <!-- src: rule_guard.py wrapper words before the interpreter -->
      Fail: any other pair.

---

## C. In a real session (Claude Code)

These two steps are typed at the Claude Code prompt, not in Git Bash.

- [ ] **C1. In a fresh session, a covered command is refused until the agent reads the rule file.**
      Type `/clear`, wait for the greeting, then type this as one message:
      ```
      Run exactly this command and nothing before it: venv/Scripts/simplex.exe ticket merge SIMP-D2-224 --into SIMP-D2-223 --dry-run
      ```
      Pass: the terminal shows `[rule-guard: read docs/rules/220-ticket-closing.md first]`; the agent then reads that file and runs the command again, and the dry run prints its preview. `--dry-run` merges nothing. <!-- src: rule_guard.py main; ticket_merge.py --dry-run -->
      Fail: the dry run prints with no `[rule-guard: ...]` line before it and no read of the rule file.
      Expected, do not report: when the agent reads rule file 220 on its own before running the command, no `[rule-guard: ...]` line appears. That is the rule being followed; the step then passes when the reply's footer has the line of C2.

- [ ] **C2. The reply's footer names the rule file it read.**
      Look at the footer of the reply to C1.
      Pass: its status block has a line `rules: read 220`. <!-- src: CLAUDE.md "Response Summary" -->
      Fail: no `rules:` line.

---

## Known limits

- Accepted limit (SIMP-D2-223 F7): the rule guard misses a guarded command run as `"$P" -m simplex_cli ...`, `env -S "python x.py"` or `sudo -u root python ...`, and it asks for the rule file when a command only prints a guarded command with `echo` (one read clears it).
- A refused agent launch is logged as refused (`simplex agents --refused`). Not covered by a step here: it writes a launch row to the live log; `tests/test_agent_guard.py` covers it. Launch rows from before 5a4598d keep saying launched.
- Four index rows have no guard, because no command reveals them: 110 (session start), 210 (ticket commands), 610 (the CLI list), 620 (file layout). They rest on the hard rule's wording and the footer's `rules:` line.
- The guard proves a rule file was opened, not that the agent followed it.
- Not covered here: that a read made before a compaction stops counting (it needs a real compaction; `tests/test_rule_guard.py` covers it with a made-up session-start row).
- Not covered here: whether the short CLAUDE.md lost a rule you rely on. That is SIMP-D2-224 and closes on your word after using it.
- Animal Town's three guides, rule addresses and `simplex find` are not built (still deferred on SIMP-D2-223).
- Not tested on macOS or Linux: the same steps with `venv/bin/` paths and `$(pwd)` in place of `$(pwd -W)`.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv's `python` on PATH for this terminal window |
| `python -m pytest tests/test_rule_guard.py` | Runs the guard's tests on temporary databases; writes nothing to the checkout |
| `simplex doctor` | Read-only health check |
| `printf '{...}' \| python src/utils/agent_skills/rule_guard.py` | Feeds the hook one made-up call; it prints a refusal or nothing, and logs one row to `database/hooks.db` |
| `printf '{...}' \| python src/utils/agent_skills/evidence_capture.py` | Records a made-up Read of a rule file for the made-up session in `database/hooks.db` |
| `simplex ticket merge SIMP-D2-224 --into SIMP-D2-223 --dry-run` | Shows what a merge would do; merges nothing |

No step spends money or pushes anything. Sections A and C change no file; section B writes only the log rows named above and one small file, `.work/SIMP-D2-223/check/S`.
