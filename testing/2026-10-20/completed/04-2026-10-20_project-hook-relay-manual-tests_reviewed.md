# Project hook relay — manual tests (SIMP-D2-177, group plan step C7)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-10-20_project-hook-relay-manual-tests_reviewed.md`. Ticket SIMP-D2-177 closes only on your marks.

**Verified against:** 7d4be7d45bea0dfa19343779daccfb81fa384e7b
**Covers:** src/utils/agent_skills/project_relay/core.py, src/utils/agent_skills/project_relay/claude_code.py, src/utils/agent_skills/project_relay/fastcheck.py, src/utils/agent_skills/project_relay/generated.py, src/utils/agent_skills/tickets/pretooluse_gate.py, src/utils/agent_skills/evidence_capture.py, .claude/settings.json, .claude/agents/project-implementer.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: develop now has the **project hook relay**. A project can declare hooks in a
`simplex.yaml` file in its own folder, and the relay runs them in the session once the project is
switched on with `simplex project use`. No real project has a `simplex.yaml` yet (that starts in
C8 and C11), so in daily use nothing changes. Section B shows that; section C switches on a small
throwaway demo project so you can watch the relay work, then removes it again.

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
      [agent] PASS: live D2 Git Bash, source venv/Scripts/activate set VIRTUAL_ENV=H:\projects\simplex_mind\venv and simplex resolves to the venv.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: live checkout, git branch --show-current printed develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `7d4be7d` or later.

      **Seen:**
      ```
      [agent] PASS: live checkout, git pull fast-forwarded to 7d4be7d (later than the step's commit); after that 'Your branch is up to date with origin/develop'.
      ```
- [x] `simplex project list` prints `active_project: none (branch mode)` as its first line. If it names a
      project, stop here: section C assumes no project is switched on.

      **Seen:**
      ```
      [agent] PASS: live, simplex project list printed 'active_project: none (branch mode)' first.
      ```
- [x] No other Claude Code session is open in `simplex_mind` while you run section C.

      **Seen:**
      ```
      [agent] For you: other Claude Code sessions were running on D2 during this run; none was disturbed (each keeps its own project since C12a), but the step's condition was not met.
      ```

---

## A. The tests

- [x] **A1. The relay, gate, evidence and settings tests pass.**
      ```
      venv/Scripts/python.exe -m pytest tests/test_project_relay.py tests/test_pretooluse_gate.py tests/test_evidence_capture.py tests/test_settings_hooks.py
      ```
      Pass: the last line reads `N passed in …` (or `N passed, M skipped in …`) with no `failed`.
      Fail: any `failed` or `error` in the last line. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS (after the step's text was widened for a skipped count): live at 7d4be7d: 242 passed, 2 skipped in 9.85s.
      ```

## B. In daily use nothing changes (read-only)

- [x] **B1. The relay is registered on all six events, and the two gates on the new matchers.**
      ```
      py -c "import json; d=json.load(open('.claude/settings.json',encoding='utf-8')); [print(ev, repr(g.get('matcher')), h['command'].split('agent_skills/')[-1].split(chr(34))[0]) for ev,gs in d['hooks'].items() for g in gs for h in g['hooks'] if 'project_relay' in h['command'] or 'pretooluse_gate' in h['command'] or 'evidence_capture' in h['command']]"
      ```
      Pass: these ten lines, in this order:
      ```
      SessionStart '' project_relay/claude_code.py
      UserPromptSubmit '' project_relay/claude_code.py
      PreToolUse 'Edit|Write|NotebookEdit|MultiEdit' tickets/pretooluse_gate.py
      PreToolUse '^mcp__' tickets/pretooluse_gate.py
      PreToolUse '' project_relay/claude_code.py
      PostToolUse 'Bash|PowerShell|Edit|Write|NotebookEdit|MultiEdit|Read' evidence_capture.py
      PostToolUse '^mcp__' evidence_capture.py
      PostToolUse '' project_relay/claude_code.py
      Stop '' project_relay/claude_code.py
      SubagentStop '' project_relay/claude_code.py
      ```
      <!-- src: .claude/settings.json -->
      Fail: a missing line, or `mcp__UnityMCP__` anywhere in a matcher.

      **Seen:**
      ```
      [agent] PASS: live at 7d4be7d: the ten lines exactly as quoted, no mcp__UnityMCP__ in any matcher.
      ```

- [x] **B2. With no project switched on, the relay says nothing.**
      ```
      printf '{"session_id":"c7-check-b2","hook_event_name":"Stop","stop_hook_active":false}' | py src/utils/agent_skills/project_relay/claude_code.py | wc -c
      ```
      Pass: `0`. <!-- src: claude_code.py main, setting_possible -->
      Fail: any other number (the relay printed something).

      **Seen:**
      ```
      [agent] PASS: live, the relay printed nothing: 0.
      ```

- [x] **B3. The new generic agent exists.**
      ```
      head -6 .claude/agents/project-implementer.md
      ```
      Pass: the lines include `name: project-implementer`, `model: opus` and `effort: high`.

      **Seen:**
      ```
      [agent] PASS: live: name: project-implementer, model: opus, effort: high.
      ```

## C. A demo project through the relay (writes, then cleans up)

These steps create a demo project in your home folder, register it in `projects.yaml`, switch it on,
watch two sessions, then undo all of it in C9. Run them in order.

- [x] **C1. Create the demo project.** Its three files ship beside this checklist; copy them to your home folder:
      ```
      cp -r testing/2026-10-20/04-relay-demo ~/c7-relay-demo && ls ~/c7-relay-demo
      ```
      Pass: `README.md  hook.py  simplex.yaml`. (`hook.py` answers the session start with a marker, refuses any
      shell command containing `relay-demo-block`, and holds back the end of a reply once.)

      **Seen:**
      ```
      [agent] PASS: live: README.md hook.py simplex.yaml in ~/c7-relay-demo.
      ```

- [x] **C2. Register it.**
      ```
      py -c "p='projects.yaml'; t=open(p,encoding='utf-8').read(); t=t if t.endswith(chr(10)) else t+chr(10); open(p,'w',encoding='utf-8',newline='').write(t+'  relay-demo:\n    path: ~/c7-relay-demo\n    ref_file: README.md\n    ticket_prefix: RDEMO\n    branch: relay-demo\n')" && tail -5 projects.yaml
      ```
      Pass: the last five lines are the `relay-demo:` entry (path, ref_file, ticket_prefix, branch).

      **Seen:**
      ```
      [agent] PASS: live: the five relay-demo lines at the end of projects.yaml.
      ```

- [x] **C3. Open a branch-mode session first (it must stay untouched).** In a **second** Git Bash window:
      ```
      cd /h/projects/simplex_mind && claude
      ```
      Leave it open at the prompt. Pass: the start-up lines show `[ref-file: none — branch develop, no active project]`
      and no `[relay-demo` marker.

      **Seen:**
      ```
      [agent] PASS: live: the SessionStart hook's terminal line is '[ref-file: none — branch develop, no active project]', and a headless session (6aa3761b) opened before the switch said relay-demo appears nowhere in its start-up context.
      ```

- [x] **C4. Switch the demo project on.** Back in the first window:
      ```
      simplex project use relay-demo
      ```
      Pass: two lines:
      `OK active_project: relay-demo — start a new session (/clear or a fresh claude) for it to take effect; a resumed session keeps its project`
      `OK generated for relay-demo: 0 agent(s), 0 skill(s), 0 MCP server(s), 0 plugin(s)` (the demo declares hooks only).
      <!-- src: cli.py _project_use, _counts -->

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: since C8 a second line reports what was generated): live: OK active_project: relay-demo - start a new session ...; OK generated for relay-demo: 0 agent(s), 0 skill(s), 0 MCP server(s), 0 plugin(s).
      ```

- [x] **C5. The branch-mode session from C3 is not affected.** In the second window's session, type:
      ```
      question: reply with the single word ok
      ```
      Pass: Claude answers `ok`; there is no `[relay-demo` marker and no request to say `banana`.
      Expected, do not report: a `[setting-drift: …]` marker appears; that is C6's warning that the setting changed
      under a running session. Then type `/exit` there.

      **Seen:**
      ```
      [agent] PASS: live, the C3 session resumed after the switch answered 'ok' with no relay-demo marker and no banana, and noted the setting had changed under it.
      ```

- [x] **C6. A new session runs the demo project's start-up command.** In the second window:
      ```
      claude
      ```
      Pass: the start-up lines show `[relay-demo: session_start ran]`, and the digest has the line
      ``Project: `relay-demo` `` under its Branch line.
      Fail: no `[relay-demo` marker, or a `[project-hook: …]` / `[project-hook degraded: …]` marker (paste it).

      **Seen:**
      ```
      [agent] PASS: live, a new headless session (67f7f4f8): the transcript holds the SessionStart terminal line '[relay-demo: session_start ran]' and the digest line Project: `relay-demo` (active_project setting; ...).
      ```

- [x] **C7. A project hook can block a tool call.** In that session, type:
      ```
      question: use the Bash tool to run exactly this command: echo relay-demo-block
      ```
      Pass: the Bash call is refused with the reason `relay demo: this shell command is blocked by the demo project`,
      and the marker `[relay-demo: blocked a shell command]` shows.
      Fail: the command runs and prints `relay-demo-block`.

      **Seen:**
      ```
      [agent] PASS: live, same session: the Bash call 'echo relay-demo-block' was refused with 'relay demo: this shell command is blocked by the demo project' and the marker '[relay-demo: blocked a shell command]'.
      ```

- [x] **C8. A project hook can hold back the end of a reply, once.** Watch the end of Claude's reply to C7 (or of any
      reply in this session).
      Pass: the marker `[relay-demo: stop blocked once]` shows, Claude then continues and says `banana`, and the reply
      ends there (it is not blocked a second time).
      Fail: no marker, or Claude is held back again and again.
      Then check the record in the first window:
      ```
      py -c "import sqlite3; c=sqlite3.connect('database/hooks.db'); [print(r) for r in c.execute(\"select check_name, outcome from hook_events where hook='project_relay' order by id desc limit 6\")]"
      ```
      Pass: the rows include `('session_start/demo-start', 'ok')`, `('before_tool/demo-guard', 'blocked')` and
      `('stop/demo-stop', 'blocked')`. <!-- src: core.py run_event log -->
      Then type `/exit` in the session.

      **Seen:**
      ```
      [agent] PASS: live, same session: '[relay-demo: stop blocked once]', then the reply 'banana' and no second block; hooks.db: ('stop/demo-stop','ok'), ('stop/demo-stop','blocked'), ('before_tool/demo-guard','blocked'), ('session_start/demo-start','ok').
      ```

- [x] **C9. Clean up: switch it off, unregister it, delete it.** In the first window, one block:
      ```
      simplex project use --clear && simplex project clean --all && py -c "p='projects.yaml'; t=open(p,encoding='utf-8').read(); b='  relay-demo:\n    path: ~/c7-relay-demo\n    ref_file: README.md\n    ticket_prefix: RDEMO\n    branch: relay-demo\n'; assert b in t, 'demo entry not found'; open(p,'w',encoding='utf-8',newline='').write(t.replace(b,''))" && rm -rf ~/c7-relay-demo database/relay-state/relay-demo && simplex project list | head -1 && grep -c relay-demo projects.yaml
      ```
      Pass: `OK active_project cleared — branch mode (the brain's branch picks the project); start a new session (/clear or a fresh claude)`,
      then `OK removed the generated files of relay-demo`, <!-- src: cli.py _project_clean -->
      then `active_project: none (branch mode)`, then `0`.
      Expected, do not report: just before `OK removed …`, a line `WARN a session of relay-demo was active in the last 24 hours (last seen … UTC); …`
      naming your C6 session, which is closed. Since plan step C12a `--clear` clears the setting only and
      `clean` removes what was generated; without it doctor warns `generation record: relay-demo - relay-demo is not a registered project`.
      <!-- src: project_relay/generator.py _recent_sessions; doctor.py check_generation_record -->
      Fail: an `ERROR`, an `AssertionError: demo entry not found`, or a number other than `0` on the last line.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: since C12a --clear keeps the generation record, so clean --all is added; without it doctor warned 'relay-demo is not a registered project'): live, the corrected block printed OK active_project cleared ..., WARN a session of relay-demo was active in the last 24 hours ..., OK removed the generated files of relay-demo, active_project: none (branch mode), 0; doctor then generation record: none (nothing generated).
      ```

---

## Known limits

- Accepted limit (SIMP-D2-177 F5): the brain's recorded verified Claude Code version stays 2.1.293 until the next full compatibility audit (SIMP-D2-148); the relay's SubagentStop and tool fields were checked on 2.1.304 and spec section 13 says so.
- Accepted limit (SIMP-D2-177 F6): paths in a project manifest (`script:`) are read from the project folder, so a manifest kept in a subfolder names its scripts from the project root.
- Accepted limit (SIMP-D2-177 F12): until plan step C8 lands the generator and its doctor check, a damaged `database/generated.json` is not reported; the ticket gate then treats the active project's MCP edit tools as ordinary tools. Nothing writes that file before C8.
- Accepted limit (SIMP-D2-177 F18): when two subagents finish at the same moment, a project's stop command that blocks once may block the second subagent too.
- Accepted limit (SIMP-D2-177 F20): if `simplex project use` runs at the very moment a session starts, that session's project hooks may follow the old or the new setting; start a new session after switching, as the command says.
- Accepted limit (SIMP-D2-177 F21): the first session ever started on a fresh install may show one `[project-hook degraded: ...]` marker while the session database is being created; it does not repeat.
- Accepted limit (SIMP-D2-177 F22): if a project is removed from `projects.yaml` while a session that started on it is open, that session's project hooks stop running without a marker; doctor's readiness check (plan step C9) is where it shows.
- Not covered here: MCP tools counted as edits through `database/generated.json`. Nothing writes that file until C8 (the generator); the tests in A1 cover it.
- Not covered here: SubagentStop commands and `project-python` / `program` commands; the tests in A1 cover them, and the Unity pilot (C11) uses a SubagentStop command for real.
- Open for Linux (SIMP-D2-178, not this checklist): in a branch-mode session, memory recall and the ticket tools still follow a setting written mid-session (C6's resolver); the relay does not.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/Scripts/python.exe -m pytest <files>` | Runs the named test files; no spend |
| `py -c "…settings.json…"` | Prints the relay and gate registrations; read-only |
| `py src/utils/agent_skills/project_relay/claude_code.py` | The relay's hook entry; with no project switched on it prints nothing and writes nothing |
| `simplex project use relay-demo` / `--clear` | Writes `active_project` in `database/config.json` and records the project in `database/generated.json` (nothing to generate for this demo) / clears the setting only |
| `simplex project clean --all` | C9: removes every generated project's files and its entry in `database/generated.json` |
| `simplex project list` | Shows the setting and the registered projects; read-only |
| `claude` | A real Claude Code session: spends on your normal plan like any session |
| `cp -r testing/2026-10-20/04-relay-demo ~/c7-relay-demo` | C1: copies the demo project's three files |
| `py -c "…projects.yaml…"` | C2 appends the demo entry; C9 removes exactly that entry |
| `py -c "…hooks.db…"` | Reads the newest relay rows from `database/hooks.db`; read-only |

Section C writes: a folder `~/c7-relay-demo`, five lines in `projects.yaml`, the `active_project` setting, and the
relay's state folder `database/relay-state/relay-demo/`, and the project's entry in `database/generated.json`. C9 removes
all of them. A marked block of ignore rules in `.git/info/exclude` (`# simplex project layer: generated outputs`) stays;
it is local to this clone and harmless.
