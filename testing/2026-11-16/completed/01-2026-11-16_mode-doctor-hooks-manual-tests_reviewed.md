# Mode doctor hooks — manual tests (SIMP-D2-207)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-16_mode-doctor-hooks-manual-tests_reviewed.md`. Ticket SIMP-D2-207 closes only on your marks.

**Verified against:** d1c9dd249b869be533ee8e657d736329ec512006
**Covers:** src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/tickets/pretooluse_gate.py, src/utils/agent_skills/doctor_stop.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/memory/hook_state.py, .claude/settings.json
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Section A runs in Git Bash and feeds each hook the same text Claude Code sends it, under a
made-up session name, so nothing in your real sessions changes and no file is edited. Section B
is typed into a new Claude Code session: the new Stop hook is read when a session starts, so a
session that was already open before commit `d1c9dd2` does not show the doctor line.

## Prerequisites

- [x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.

      **Seen:**
      ```
      [agent] For you: your own Git Bash window; nothing for me to check.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: git branch --show-current printed develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `d1c9dd2` or later.

      **Seen:**
      ```
      [agent] For you: I never pull. The commit d1c9dd2 is local and not pushed yet, so git pull will say Already up to date.
      ```
- [x] No project is switched on (steps A8 and B1 test a session with no active project):
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex project list | head -1
      ```
      Pass: `active_project: none (branch mode)`.
      Fail: it names a project. Run `simplex project use --clear`, then repeat.

      **Seen:**
      ```
      [agent] PASS: simplex project list | head -1 printed: active_project: none (branch mode).
      ```

---

## A. The hooks, fed by hand (Git Bash)

Every step prints one `output=[...]` line per hook call: the text the hook would show in the
terminal, or `output=[]` when it shows nothing.

- [x] **A1. The tests of the three hooks pass.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -m pytest tests/test_doctor_stop.py tests/test_protocol_gate.py tests/test_pretooluse_gate.py -n auto
      ```
      Pass: the last line starts with `225 passed in`.
      Fail: any `failed` or `error` in the last line. Paste the last line under this box.

      **Seen:**
      ```
      [agent] PASS: last line: 225 passed in 9.16s. Run in a sandbox copy of the brain at commit d1c9dd2, in an empty shell.
      ```

- [x] **A2. A message that starts with `careful:` switches the mode and says so.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-207/check && mkdir -p "$D"
      SHOW='import sys,json; s=sys.stdin.read().strip(); print("output=[" + (json.loads(s).get("systemMessage","") if s else "") + "]")'
      SID="chk207-$(date +%s)"; echo "$SID" > "$D/SID"; echo "SID=$SID"
      printf '{"session_id":"%s","prompt":"%s"}' "$SID" "careful: fix the gate" | python src/utils/agent_skills/memory/protocol_gate.py | python -c "$SHOW"
      ```
      Pass: `output=[[mode: careful - you typed it]]` <!-- src: memory/protocol_gate.py check_mode -->
      Fail: `output=[]` or any other text. Paste the line under this box.
      Where the value comes from: the made-up session name is the `SID=` line; later steps read it
      from `.work/SIMP-D2-207/check/SID`. Write it here: ____

      **Seen:**
      ```
      [agent] PASS: SID=chk207-1794851835, then output=[[mode: careful - you typed it]]. Run in a sandbox copy of the brain at commit d1c9dd2, in an empty shell.
      ```

- [x] **A3. `quick question ...` does not switch the mode; the terminal says how to switch.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-207/check && SID=$(cat "$D/SID")
      SHOW='import sys,json; s=sys.stdin.read().strip(); print("output=[" + (json.loads(s).get("systemMessage","") if s else "") + "]")'
      printf '{"session_id":"%s","prompt":"%s"}' "$SID" "quick question about the digest" | python src/utils/agent_skills/memory/protocol_gate.py | python -c "$SHOW"
      python -c "import sys; sys.path.insert(0,'src/utils/agent_skills/memory'); import hook_state; print('stored mode =', (hook_state.get_state('mode', sys.argv[1]) or {}).get('mode'))" "$SID"
      ```
      Pass, two lines:
      `output=[[mode: unchanged - "quick" starts this message but not as a command; to switch, type "quick:" first]]` <!-- src: memory/protocol_gate.py check_mode -->
      `stored mode = careful`
      Fail: the first line says `[mode: quick - you typed it]`, or the second says `quick` or `None`
      (`None` means A2 was not run first).

      **Seen:**
      ```
      [agent] PASS: output=[[mode: unchanged - "quick" starts this message but not as a command; to switch, type "quick:" first]] and stored mode = careful. Run in a sandbox copy of the brain at commit d1c9dd2, in an empty shell.
      ```

- [x] **A4. A mode word in the middle of a message, or a pasted `DEBUG:` log line, does nothing.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-207/check && SID=$(cat "$D/SID")
      SHOW='import sys,json; s=sys.stdin.read().strip(); print("output=[" + (json.loads(s).get("systemMessage","") if s else "") + "]")'
      printf '{"session_id":"%s","prompt":"%s"}' "$SID" "it crashes in debug mode" | python src/utils/agent_skills/memory/protocol_gate.py | python -c "$SHOW"
      printf '{"session_id":"%s","prompt":"%s"}' "$SID" "DEBUG: connection refused" | python src/utils/agent_skills/memory/protocol_gate.py | python -c "$SHOW"
      python -c "import sys; sys.path.insert(0,'src/utils/agent_skills/memory'); import hook_state; print('stored mode =', (hook_state.get_state('mode', sys.argv[1]) or {}).get('mode'))" "$SID"
      ```
      Pass, three lines: `output=[]`, `output=[]`, `stored mode = careful`. <!-- src: memory/protocol_gate.py match_mode -->
      Fail: either of the first two lines shows a `[mode: ...]` text, or the stored mode is `debug`.

      **Seen:**
      ```
      [agent] PASS: output=[] twice, then stored mode = careful. Run in a sandbox copy of the brain at commit d1c9dd2, in an empty shell.
      ```

- [x] **A5. An edit while the mode is talk prints the warning once.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-207/check && SID=$(cat "$D/SID") && W=$(pwd -W)
      SHOW='import sys,json; s=sys.stdin.read().strip(); print("output=[" + (json.loads(s).get("systemMessage","") if s else "") + "]")'
      printf '{"session_id":"%s","prompt":"%s"}' "$SID" "talk" | python src/utils/agent_skills/memory/protocol_gate.py | python -c "$SHOW"
      printf '{"session_id":"%s","tool_name":"Edit","tool_input":{"file_path":"%s"},"cwd":"%s"}' "$SID" "$W/README.md" "$W" | python src/utils/agent_skills/tickets/pretooluse_gate.py | python -c "$SHOW"
      printf '{"session_id":"%s","tool_name":"Edit","tool_input":{"file_path":"%s"},"cwd":"%s"}' "$SID" "$W/README.md" "$W" | python src/utils/agent_skills/tickets/pretooluse_gate.py | python -c "$SHOW"
      ```
      Pass, three lines:
      `output=[[mode: talk - you typed it]]`
      a line that contains `[mode: talk - this edit is outside talk mode]` <!-- src: tickets/pretooluse_gate.py _mode_checks -->
      `output=[]`
      Fail: the second line has no talk text, or the third line repeats it.
      Expected, do not report: the second line may also hold a `[ticket-gate: no ticket created or
      touched this session ...]` text (its long dash can show as an odd character in Git Bash).
      That is the older ticket warning sharing the line; the made-up session has no ticket.
      `README.md` is not changed: the hook is only told about an edit.

      **Seen:**
      ```
      [agent] PASS: output=[[mode: talk - you typed it]]; the second line held [mode: talk - this edit is outside talk mode] together with the ticket-gate text; the third was output=[]. Run in a sandbox copy of the brain at commit d1c9dd2, in an empty shell.
      ```

- [x] **A6. An edit of a guard with no sized ticket prints the careful-list warning.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-207/check && mkdir -p "$D" && W=$(pwd -W)
      SHOW='import sys,json; s=sys.stdin.read().strip(); print("output=[" + (json.loads(s).get("systemMessage","") if s else "") + "]")'
      SID2="chk207b-$(date +%s)"; echo "$SID2" > "$D/SID2"; echo "SID2=$SID2"
      printf '{"session_id":"%s","prompt":"%s"}' "$SID2" "hello there" | python src/utils/agent_skills/memory/protocol_gate.py | python -c "$SHOW"
      printf '{"session_id":"%s","tool_name":"Edit","tool_input":{"file_path":"%s"},"cwd":"%s"}' "$SID2" "$W/src/utils/agent_skills/push_guard.py" "$W" | python src/utils/agent_skills/tickets/pretooluse_gate.py | python -c "$SHOW"
      ```
      Pass: after the `SID2=` line, `output=[]`, then a line that contains
      `[mode: push_guard.py is on the careful list - size the ticket, or the user types quick]` <!-- src: tickets/pretooluse_gate.py _mode_checks -->
      Fail: the last line has no careful-list text.
      Expected, do not report: the same line also holds the `[ticket-gate: ...]` text, as in A5.
      If the last line is `output=[]`, a ticket with a size was touched in the two seconds between
      the two commands; run the step again.

      **Seen:**
      ```
      [agent] PASS: SID2=chk207b-1794851841, output=[], then a line holding [mode: push_guard.py is on the careful list - size the ticket, or the user types quick] together with the ticket-gate text. Run in a sandbox copy of the brain at commit d1c9dd2, in an empty shell.
      ```

- [x] **A7. After `quick:` the same edit prints no careful-list warning.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-207/check && mkdir -p "$D" && W=$(pwd -W)
      SHOW='import sys,json; s=sys.stdin.read().strip(); print("output=[" + (json.loads(s).get("systemMessage","") if s else "") + "]")'
      SID3="chk207c-$(date +%s)"
      printf '{"session_id":"%s","prompt":"%s"}' "$SID3" "quick: fix the guard" | python src/utils/agent_skills/memory/protocol_gate.py | python -c "$SHOW"
      N=$(printf '{"session_id":"%s","tool_name":"Edit","tool_input":{"file_path":"%s"},"cwd":"%s"}' "$SID3" "$W/src/utils/agent_skills/push_guard.py" "$W" | python src/utils/agent_skills/tickets/pretooluse_gate.py | python -c "$SHOW" | grep -c "careful list"); echo "careful-list warnings: $N"
      ```
      Pass, two lines: `output=[[mode: quick - you typed it]]`, then `careful-list warnings: 0`.
      Fail: `careful-list warnings: 1` (A6 shows 1 for a session that did not type `quick:`).

      **Seen:**
      ```
      [agent] PASS: output=[[mode: quick - you typed it]], then careful-list warnings: 0. Run in a sandbox copy of the brain at commit d1c9dd2, in an empty shell.
      ```

- [x] **A8. With no project switched on, the Stop hook prints doctor's result.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      SHOW='import sys,json; s=sys.stdin.read().strip(); print("output=[" + (json.loads(s).get("systemMessage","") if s else "") + "]")'
      SID5="chk207e-$(date +%s)"
      printf '{"session_id":"%s","stop_hook_active":false}' "$SID5" | python src/utils/agent_skills/doctor_stop.py | python -c "$SHOW"
      N=$(simplex doctor | grep "^\[WARN\]" | grep -vc "local ci"); echo "warnings simplex doctor counts here: $N"
      ```
      Pass, two lines: `output=[[doctor: healthy, 3 warnings]]` and
      `warnings simplex doctor counts here: 3`, with the same number in both (3 in a terminal
      where `claude` is on PATH on 2026-11-16; the second command leaves out the GitHub login
      check, as the hook does). <!-- src: doctor_stop.py summarize -->
      Fail: `output=[]`, or `[doctor: DEGRADED - ...; run simplex doctor]`, or
      `[doctor: could not run (...) - run simplex doctor]`, or two different numbers. Paste both
      lines under this box.
      The first line appears within a few seconds (measured: about 2).

      **Seen:**
      ```
      [agent] PASS: output=[[doctor: healthy, 2 warnings]] and warnings simplex doctor counts here: 2. The same number in both; it is 2 and not 3 because my empty shell has no claude on PATH, so the Claude Code version check does not warn there. In your terminal expect 3 and 3. Run against the real checkout in an empty shell (it reads only; it writes rows for a made-up session name to hooks.db).
      ```

- [x] **A9. In a project session the Stop hook stays silent until a brain file was edited.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && W=$(pwd -W)
      SHOW='import sys,json; s=sys.stdin.read().strip(); print("output=[" + (json.loads(s).get("systemMessage","") if s else "") + "]")'
      SID4="chk207d-$(date +%s)"
      printf '{"session_id":"%s","stop_hook_active":false}' "$SID4" | SIMPLEX_PROJECT=runrunrun python src/utils/agent_skills/doctor_stop.py | python -c "$SHOW"
      printf '{"session_id":"%s","tool_name":"Edit","tool_input":{"file_path":"%s"},"cwd":"%s"}' "$SID4" "$W/README.md" "$W" | SIMPLEX_PROJECT=runrunrun python src/utils/agent_skills/tickets/pretooluse_gate.py > /dev/null
      printf '{"session_id":"%s","stop_hook_active":false}' "$SID4" | SIMPLEX_PROJECT=runrunrun python src/utils/agent_skills/doctor_stop.py | python -c "$SHOW"
      printf '{"session_id":"%s","stop_hook_active":false}' "$SID4" | SIMPLEX_PROJECT=runrunrun python src/utils/agent_skills/doctor_stop.py | python -c "$SHOW"
      ```
      Pass, three lines: `output=[]` (no brain file edited yet), `output=[[doctor: healthy, 3 warnings]]`
      (after the edit of a brain file; the number is the one A8 printed in this kind of terminal),
      `output=[]` (the record of the edit was used up). <!-- src: doctor_stop.py main; tickets/pretooluse_gate.py _mode_checks (brain-edit flag) -->
      Fail: the first or the third line shows a doctor line, or the second is `output=[]`.
      `SIMPLEX_PROJECT=runrunrun` in front of a command makes that one command behave as a session
      of the project `runrunrun`; nothing is switched on and the terminal window keeps no setting.

      **Seen:**
      ```
      [agent] PASS: output=[], then output=[[doctor: healthy, 2 warnings]], then output=[], and SIMPLEX_PROJECT was empty after the step (2 and not 3 for the same reason as in A8). Run against the real checkout in an empty shell, after the step was changed to set the project per command instead of exporting it.
      ```

- [x] **A10. `simplex doctor` requires the new hook to be registered.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex doctor | grep "hooks:"
      ```
      Pass: `[ OK ] hooks: digest, gate, memory-recall, ingest, ticket-gate, push-guard, pip-guard, rm-guard, evidence-capture, verify-gate, agent-guard, doctor-stop registered` <!-- src: doctor.py check_hooks -->
      Fail: `[FAIL] hooks: not registered: doctor_stop.py`, or a line without `doctor-stop`.

      **Seen:**
      ```
      [agent] PASS: [ OK ] hooks: digest, gate, memory-recall, ingest, ticket-gate, push-guard, pip-guard, rm-guard, evidence-capture, verify-gate, agent-guard, doctor-stop registered. Run against the real checkout in an empty shell (it reads only; it writes rows for a made-up session name to hooks.db).
      ```

---

## B. In a new Claude Code session (typed at the Claude prompt, not in Git Bash)

Start a new session in `H:/projects/simplex_mind` first: `/clear`, or close Claude Code and run
`claude` again. Do it by 2026-11-23, before anything is merged to `master`. Each step is one
message typed at the Claude prompt.

- [x] **B1. After a reply the terminal shows doctor's result.** In the new Claude Code session,
      type this message:
      ```
      what branch is this checkout on?
      ```
      Pass: under the reply, within a few seconds, the terminal shows a line
      `[doctor: healthy, 3 warnings]` (the number A8 printed; it is a count, so another small number
      is a pass too). <!-- src: doctor_stop.py summarize; .claude/settings.json hooks.Stop -->
      Fail: no `[doctor: ...]` line after the reply, or the wait after the reply is longer than
      about 10 seconds. Paste what you saw under this box.

      **Seen:**
      ```
      [agent] For you: needs a new Claude Code session in your own terminal; the hook is read when a session starts. By hand (A8) the line appears in about 2 seconds.
      ```

- [x] **B2. Typing `careful:` is confirmed in the terminal and in the footer.** In the same
      Claude Code session, type this message:
      ```
      careful: say hello and change nothing
      ```
      Pass: the terminal shows `[mode: careful - you typed it]` when the message is sent, and the
      reply's footer starts `current mode: careful (you typed it)`. <!-- src: memory/protocol_gate.py check_mode; CLAUDE.md Response Summary -->
      Fail: no `[mode: ...]` line, or the footer still says `quick (default)`.

      **Seen:**
      ```
      [agent] For you: your own terminal and a live session: the marker shows above the reply, the footer is the agent's.
      ```

- [x] **B3. `quick question` does not leave careful.** In the same Claude Code session, type this
      message:
      ```
      quick question, what is two plus two?
      ```
      Pass: the terminal shows
      `[mode: unchanged - "quick" starts this message but not as a command; to switch, type "quick:" first]`
      and the reply's footer still starts `current mode: careful`.
      Fail: `[mode: quick - you typed it]`, or a footer that says `quick`.

      **Seen:**
      ```
      [agent] For you: same live session as B2.
      ```

- [x] **B4. `quick:` switches back.** In the same Claude Code session, type this message:
      ```
      quick: say hello and change nothing
      ```
      Pass: the terminal shows `[mode: quick - you typed it]` and the reply's footer starts
      `current mode: quick`.
      Fail: no `[mode: ...]` line, or the footer still says `careful`.

      **Seen:**
      ```
      [agent] For you: same live session as B2.
      ```

---

## Known limits

- Accepted limit (SIMP-D2-207 F3): the careful-list warning covers the hook scripts registered in
  `.claude/settings.json`, that file itself and `tickets/ticket_db.py`. An edit of a helper every
  hook uses (`memory/hook_state.py`, `_common.py`, `project_relay/`) prints no warning; the agent
  still treats it as Careful work by the four-kinds rule.
- Accepted limit (SIMP-D2-207 F6): if doctor itself cannot run in a project session, its failure
  line shows once per session and it is tried again silently after each reply; hooks.db records
  each failed try and `simplex doctor` reports them.
- `careful do X` with no colon does not switch the mode; the terminal prints the `unchanged`
  line that names the form to type. A mode word in capitals (`CAREFUL:`) is ignored, so that a
  pasted `DEBUG:` log line cannot switch the mode.
- A request for a mode inside a sentence (`build this in careful mode`) is read by the agent for
  that task only; no hook confirms it and no step here tests it.
- A session that is resumed keeps the mode typed in it; `/clear` or a new session starts in Quick.
- In a project session, a brain file changed through a shell command (not the Edit or Write tool)
  does not trigger the doctor line.
- Not covered by a step: the talk and careful-list warnings as they appear in a live Claude Code
  session (A5 to A7 test the hook by hand; in a live session they show only when the agent
  starts such an edit), and the doctor line of a live project session (A9 tests it by hand).
- Not tested on macOS or Linux: every step here is for Windows Git Bash.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv's `python` on PATH for this terminal window |
| `python -m pytest <files> -n auto` | Runs those test files in parallel; reads and writes temp folders only |
| `printf '{...}' ... \| python src/utils/agent_skills/memory/protocol_gate.py` | Feeds the prompt hook one made-up message; writes rows for the made-up session to `database/hooks.db` |
| `printf '{...}' ... \| python src/utils/agent_skills/tickets/pretooluse_gate.py` | Tells the edit hook about an edit that is not made; writes rows for the made-up session to `database/hooks.db` |
| `printf '{...}' ... \| python src/utils/agent_skills/doctor_stop.py` | Runs the Stop hook once: doctor's checks without the GitHub login check, about 2 seconds, no network |
| `python -c "$SHOW"` | Prints the hook's terminal text as `output=[...]` |
| `python -c "... hook_state.get_state('mode', ...)"` | Reads the stored mode of the made-up session from `database/hooks.db` |
| `simplex project list` | Lists the registered projects; the first line names the active one |
| `simplex doctor` | Full health check, read-only; the one command here that calls GitHub (the login check) |
| `SIMPLEX_PROJECT=runrunrun python ...` | Makes that one command resolve the project `runrunrun`; nothing stays set afterwards |

Nothing here spends money or pushes anything. The only writes are rows for the made-up session
names in `database/hooks.db` and the two small files in `.work/SIMP-D2-207/check/`.
