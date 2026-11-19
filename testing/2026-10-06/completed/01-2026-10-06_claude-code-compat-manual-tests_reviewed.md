# Claude Code 2.1.291 compatibility fixes and the ingest staleness alarm (SIMP-D2-148, SIMP-D2-147)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D2-214).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete". Agent ruling: the compatibility fixes for Claude Code 2.1.291 and the ingest staleness alarm have run daily since October (doctor's ingest lines read OK live); Claude Code is now 2.1.326, so the next audit is SIMP-D2-216; the agent pass marked 12 of 14. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-06_claude-code-compat-manual-tests_reviewed.md`. Tickets SIMP-D2-148 and
SIMP-D2-147 close only on your marks.

**Verified against:** 47b0f4f; steps P3, A1, A2, B2, E2, F1 corrected on 2026-10-19 against 0b1b8e2 for later code (SIMP-L3-047); P3, B2, C1, C2, E2 corrected and G1 removed on 2026-11-17 against cdc2b95 (SIMP-D2-214)
**Covers:** src/utils/agent_skills/_common.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/conversation/conversation_ingest.py, src/utils/agent_skills/conversation/conversation_db.py, src/utils/agent_skills/memory/hook_state.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/push_guard.py, .claude/settings.json
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code). Run every step on `develop`, in a plain Git Bash
window, not inside a Claude session. Since the project-layer migration the brain stays on
`develop`; the old `animal-town` brain branch is archived, so there is no branch to return to.

## Prerequisites

- [ ] **P1.** Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      Pass: the prompt starts with `(venv)`.
      Fail: `simplex: command not found` in later steps. Paste the line under this box.
- [ ] **P2.** Switch this checkout to `develop` and confirm it:
      ```
      git checkout develop
      git branch --show-current
      ```
      Pass: the last line is `develop`.
      Fail: any other branch name, or `error: Your local changes ... would be overwritten`. Paste it.
- [ ] **P3.** The fix commit is present:
      ```
      cd /h/projects/simplex_mind && git merge-base --is-ancestor 47b0f4f HEAD && echo PRESENT
      ```
      Pass: `PRESENT`.
      Fail: nothing printed: this checkout does not have the change; stop here.

**Expected, do not report:** `git pull` is not part of this round — `develop` is ahead of
origin on purpose until you approve the change.

---

## A. `simplex doctor` knows which Claude Code the brain was checked against

- [ ] **A1. Doctor prints the verified and installed versions.**
      ```
      simplex doctor | grep "claude code"
      ```
      Pass: one line, either
      `[ OK ] claude code: verified against 2.1.293, installed 2.1.293`
      or, if Claude Code has updated itself since 2026-10-06,
      `[WARN] claude code: verified against 2.1.293, installed <newer> — newer than the last compatibility audit`.
      (The verified version was 2.1.291 when this was written; SIMP-L3-023 raised it to 2.1.293 on 2026-10-07.)
      <!-- src: doctor.py check_claude_code_version; _common.py CLAUDE_CODE_VERIFIED_VERSION -->
      Fail: no output (the check is missing), or a version older than 2.1.293 shown as a WARN.
      Write the line you saw here: ____
- [ ] **A2. A newer Claude Code produces the warning and the instruction.** This puts a
      one-line fake `claude` in a temp folder for the length of one command, then deletes it.
      ```
      F="$(cygpath -u "$TEMP")/fakeclaude148"; mkdir -p "$F" && printf '@echo 9.9.9 (Claude Code)\r\n' > "$F/claude.cmd" && PATH="$F:$PATH" simplex doctor | grep -A1 "claude code"; rm -rf "$F"
      ```
      Pass: two lines —
      `[WARN] claude code: verified against 2.1.293, installed 9.9.9 — newer than the last compatibility audit`
      `       -> re-run the compatibility audit (ticket SIMP-D2-148: hook payloads, transcript record shapes, project-folder naming), then bump CLAUDE_CODE_VERIFIED_VERSION in src/utils/agent_skills/_common.py`
      <!-- src: doctor.py check_claude_code_version -->
      Fail: the line still names the real installed version (the fake was not picked up), or there is no `->` line.
- [ ] **A3. The fake is gone and the real version is back.**
      ```
      simplex doctor | grep "claude code"
      ```
      Pass: the same line you wrote in A1.
      Fail: `installed 9.9.9` — the temp folder was not removed; run `rm -rf "$(cygpath -u "$TEMP")/fakeclaude148"` and repeat.

## B. The ingest staleness alarm (SIMP-D2-147)

- [ ] **B1. Doctor reports that the transcript folders resolve and the database is keeping up.**
      ```
      simplex doctor | grep -E "ingest (discovery|freshness)"
      ```
      Pass: two lines —
      `[ OK ] ingest discovery: 2 transcript dir(s) resolved`
      `[ OK ] ingest freshness: 2 transcript dir(s) within 15 min of the DB`
      (the number is how many projects' transcript folders exist; `2` on 2026-10-06).
      <!-- src: doctor.py check_ingest_discovery, check_ingest_freshness; conversation_ingest.py INGEST_STALE_SECONDS -->
      Fail: no output, or `[WARN] ingest discovery: no transcript directory resolves for the simplex_mind repo`.
      **Expected, do not report:** `[WARN] ingest freshness: conversation DB is N min behind ...`
      if a Claude session has been working for more than 15 minutes without the 5-minute
      scheduled ingest running — that is the alarm doing its job; run
      `python src/utils/agent_skills/conversation/conversation_ingest.py` and repeat B1.
- [ ] **B2. The stale and nothing-resolves cases are covered by tests** (they cannot be produced
      on the live database without breaking it).
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && python -m pytest tests/test_doctor.py tests/test_session_digest.py tests/test_conversation_ingest.py -k "ingest_freshness or ingest_health or ingest_discovery or stale_ingest or unresolved or staleness"
      ```
      Pass: the last line starts `12 passed,` (`12 passed, 306 deselected in` on 2026-11-17; the deselected count grows as the three files gain tests).
      Fail: any `failed` or `error` in the last line. Paste it.

## C. Hooks no longer treat Claude Code's own messages as your prompts

Runs inside the plain Git Bash window. It feeds two fake prompts to the two prompt hooks
the way Claude Code does, then reads what each hook logged. Writes four log rows to
`database/hooks.db` (runtime log, not memory) under a session id C1 mints and saves to
`.work/SIMP-D2-148/check/SID` for C2. (A third prompt hook, `subconscious_recall`, was retired
on 2026-10-27, SIMP-D2-197.)

- [ ] **C1. Send a usage-limit "continue" message and a background-task notice to each hook.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-148/check && mkdir -p "$D"
      SID="chk148-$(date +%s)"; echo "$SID" > "$D/SID"; echo "SID=$SID"
      P='{"session_id":"'$SID'","prompt":"Your claude.ai usage is available again before the usage-limit reset. Continue the task you were working on."}'
      N='{"session_id":"'$SID'","prompt":"<system-reminder>\n[SYSTEM NOTIFICATION - NOT USER INPUT]\nThis is an automated background-task event, NOT a message from the user.\n\n<task-notification>\n<task-id>abc</task-id>\n<summary>done</summary>\n</task-notification>"}'
      for h in memory/memory_recall.py memory/protocol_gate.py; do printf '%s' "$P" | python src/utils/agent_skills/$h >/dev/null 2>&1 || echo "FAIL exit=$? $h"; printf '%s' "$N" | python src/utils/agent_skills/$h >/dev/null 2>&1 || echo "FAIL exit=$? $h"; done
      ```
      Pass: one line, `SID=chk148-` followed by digits, and nothing else.
      Fail: any line starting `FAIL exit=`. Paste it.
      Write the SID here (for your record; C2 reads it from the file): ____
- [ ] **C2. Every hook logged a skip, with the right reason.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && SID=$(cat .work/SIMP-D2-148/check/SID)
      python -c "import sqlite3,sys; c=sqlite3.connect('file:database/hooks.db?mode=ro',uri=True); [print(*r) for r in c.execute('select hook, outcome, reason from hook_events where session_id=? order by hook, reason',(sys.argv[1],))]" "$SID"
      ```
      Pass: exactly these four lines —
      ```
      memory_recall skipped harness-prompt
      memory_recall skipped task-notification
      protocol_gate skipped harness-prompt
      protocol_gate skipped task-notification
      ```
      <!-- src: hook_state.py is_task_notification, is_harness_prompt; _common.py HARNESS_PROMPT_PREFIXES; protocol_gate.py main -->
      Fail: fewer than four lines (C1 has not run), or any line reading
      `fired`, `no-match` or an empty reason — before this change `protocol_gate` never
      logged `harness-prompt`, and `memory_recall` did not recognise this wording.

## D. A prompt typed while the agent is working is stored

On 2026-09-07 you typed "no we're not merging to master" while the agent was mid-turn. Claude
Code wrote it as an attachment record, and the ingest never stored it. It was re-ingested with
the new code on 2026-10-06, before Claude Code's 30-day cleanup removed the transcript.

- [ ] **D1. The lost prompt is in conversation history, in its own session.**
      ```
      python -c "import sqlite3; c=sqlite3.connect('file:database/conversation_history.db?mode=ro',uri=True); print(c.execute('select count(*) from messages where role=? and kind=? and session_id like ? and content like ?',('user','text','5bd1ca38%','no we%not merging to master')).fetchone()[0])"
      ```
      Pass: `1`.
      <!-- src: conversation_ingest.py _queued_human_prompt, parse_jsonl_file -->
      Fail: `0` — the row was not stored. Paste the output.

## E. The push guard covers the Monitor tool, and the hook timeouts are longer

- [ ] **E1. A push of a project branch through the Monitor tool is denied.** Feeds the guard
      the payload Claude Code would send; nothing is pushed. Writes one log row to `database/hooks.db`.
      ```
      printf '%s' '{"session_id":"chk148-monitor","tool_name":"Monitor","tool_input":{"command":"git push origin animal-town"},"cwd":"H:/projects/simplex_mind"}' | python src/utils/agent_skills/push_guard.py | grep -o '"permissionDecision": "deny"'
      ```
      Pass: `"permissionDecision": "deny"`.
      <!-- src: push_guard.py GATED_TOOLS, main -->
      Fail: no output — before this change the guard ignored every tool except Bash and PowerShell.
- [ ] **E2. The settings file names Monitor and gives the three gate hooks 30 seconds.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && python -c "import json; d=json.load(open('.claude/settings.json')); [print(ev, h.get('matcher','-'), x.get('timeout'), s) for ev,hs in d['hooks'].items() for h in hs for x in h['hooks'] for s in ('push_guard.py','agent_guard.py','pretooluse_gate.py','protocol_gate.py') if s in x['command']]"
      ```
      Pass: these five lines (the push guard's matcher names Monitor; every gate hook has 30 seconds;
      the agent guard came on 2026-10-13, 51c8349) —
      ```
      UserPromptSubmit  30 protocol_gate.py
      PreToolUse Edit|Write|NotebookEdit|MultiEdit 30 pretooluse_gate.py
      PreToolUse ^mcp__ 30 pretooluse_gate.py
      PreToolUse Bash|PowerShell|Monitor 30 push_guard.py
      PreToolUse Agent|Write|Skill 30 agent_guard.py
      ```
      <!-- src: .claude/settings.json PreToolUse and UserPromptSubmit hook entries -->
      Fail: `Bash|PowerShell` without `Monitor` on the push_guard line, or a timeout other than 30. Paste the lines.

## F. Nothing else broke

- [ ] **F1. The whole test suite passes.**
      ```
      python -m pytest
      ```
      Pass: the last line reads `N passed in` (N was 1098 on 2026-10-19 on macOS; Windows may also show some `skipped`), with no `failed` or `error`.
      Fail: any `failed` or `error` in the last line. Paste the last ten lines.

---

## Known limits

- **The hooks were fed payloads by hand (C, E1).** No live Claude session on `develop` was
  used, so the new matcher and the 30-second timeouts in `.claude/settings.json` are shown
  present (E2), not shown firing. They take effect in sessions started on a checkout that
  carries this commit.
- **Payload shapes came from the Claude Code binary's strings and from `hooks.db`**, not from
  a captured live payload. The audit recorded this as not established.
- **The staleness warning itself (B) is proven by tests only.** On 2026-10-06 the live
  database was fresh, so B1 shows the `OK` lines.
- **The session digest's `INGEST STALE` / `INGEST NOT FINDING THIS REPO` lines** print nothing
  when ingest is fresh, so there is no step for them; `simplex digest | grep -c "INGEST"` printed
  `0` on 2026-10-06. Their text is covered by `tests/test_session_digest.py`.
- **Old tool rows are not rewritten.** Instructions sent to subagents (`SendMessage`), `Grep`/
  `Glob` paths and plan text are kept for sessions ingested from now on; rows stored before
  this change still hold only what they held (re-ingest never overwrites a stored row).
- **The folder-naming rule** (`_common.claude_project_folder`) is covered by tests only; the
  macOS/Linux half cannot be exercised on this machine.
- **Not in this change, ticketed separately:** token usage stored once per content block
  (SIMP-D2-149), subagent transcripts never ingested (SIMP-D2-150, waits on your decision),
  failed commands leaving no evidence row (SIMP-D2-151), statusline fields (SIMP-D2-152),
  leftover headless folders (SIMP-D2-153).
- **Docs not updated** (other files, your call): `SETUP.md` and `SETUP-WINDOWS.md` say doctor
  has 16 checks (now 19); `database/ARCHITECTURE.md`, `AGENTS.md` and `AGENT_PROTOCOL.md`
  describe the skip reasons as they were; `PRIVACY.md` does not mention that tool rows now
  carry SendMessage and plan text or that mid-turn prompts are stored.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv's `python` on PATH for this terminal window |
| `git checkout develop` | Switches this checkout to develop; no data is touched (the databases are not in git) |
| `simplex doctor` | Read-only health report, 19 checks; runs `claude --version` once (no model call, no spend) |
| `simplex digest` | Prints the session-start digest; read-only |
| `python -m pytest ...` | Runs the brain's tests against temp databases; touches nothing under `database/` |
| `python src/utils/agent_skills/<hook>.py` with a payload on stdin (C1, E1) | Runs one hook the way Claude Code does; writes one log row per run to `database/hooks.db`, nothing else |
| `python -c "..."` (C2, D1) | Read-only query of `hooks.db` / `conversation_history.db` (opened `mode=ro`) |
| `python -c "... .claude/settings.json ..."` (E2) | Lists the gate hooks' matchers and timeouts; read-only |
| `python src/utils/agent_skills/conversation/conversation_ingest.py` | Ingests new transcript lines into `conversation_history.db`; safe to repeat |

No step calls a model, pushes, or spends money.
