# C13b general agents and project pushes — manual tests (SIMP-D2-191)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `09-2026-10-21_c13b-general-agents-and-project-pushes-manual-tests_reviewed.md`. Ticket SIMP-D2-191 closes only on your marks.

Group plan step C13b on D2: an agent pushes a project repo only when its ref file allows it (and only after
asking you), doctor lists unpushed project commits, the ticket gate takes Unity's read-only actions from the
Unity manifest instead of brain code, and develop's three Unity agents gave way to a general `verifier` and a
fuller `project-implementer`.

**Verified against:** 901d045f6688537eeb22247128ce3d787d03d63f
**Covers:** src/utils/agent_skills/push_guard.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/tickets/pretooluse_gate.py, src/utils/agent_skills/evidence_capture.py, src/utils/agent_skills/project_relay/manifest.py, src/utils/agent_skills/project_relay/generator.py, src/utils/agent_skills/project_relay/generated.py, src/simplex_cli/cli.py, .claude/agents/verifier.md, .claude/agents/project-implementer.md, .claude/skills/checklist-pass/SKILL.md; the Unity repo's simplex.yaml and CLAUDE.md.ref (`ea8f1ea`)
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Nothing in this checklist pushes anything. Sections A and C hand the hooks the exact tool call a Claude session
would send and read their decision; the hooks only decide, they never run git or Unity.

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
      [agent] PASS: live D2 Git Bash in H:/projects/simplex_mind, the venv's simplex and python used for every step.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: live checkout, git branch --show-current printed develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `901d045` or later.

      **Seen:**
      ```
      [agent] PASS: live checkout after the push of 779faab: git pull printed 'Already up to date.' (HEAD 779faab, later than 901d045).
      ```
- [x] animal-town is generated (C and E need its record):
      ```
      venv/Scripts/python.exe -c "import json;print(sorted(json.load(open('database/generated.json'))['projects']))"
      ```
      Pass: `['animal-town']`. Fail: anything else; then run `simplex project use animal-town`, then
      `simplex project use --clear` (the generated files stay), and repeat.

      **Seen:**
      ```
      [agent] PASS: live, printed ['animal-town'].
      ```

---

## A. The push guard and project repos

Each step prints the hook's answer (nothing for an allowed push), then the decision it logged. Run them in one
Git Bash window: A1 sets `SID`, the others reuse it.

- [x] **A1. A Unity push to its own origin is allowed (its ref file says `- Pushing: allowed after the user says yes`).**
      ```
      SID=c13b-$(date +%s); echo "SID=$SID"; echo '{"tool_name":"Bash","tool_input":{"command":"git -C H:/projects/PROJECT_ANIMAL_TOWN push origin main"},"session_id":"'$SID'","hook_event_name":"PreToolUse","cwd":"H:/projects/simplex_mind"}' | py src/utils/agent_skills/push_guard.py; venv/Scripts/python.exe -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='push_guard' and session_id=? order by id desc limit 1\",(sys.argv[1],)).fetchone())" "$SID"
      ```
      Pass: `SID=c13b-…`, no hook output, then `('skipped', 'project-push-allowed:animal-town')`.
      <!-- src: push_guard.py _decide_project -->
      Fail: a `[push-guard: denied …]` line, or `None` (no decision logged). Paste it under this box.
      Expected, do not report: `skipped` is how the hook logs a push it lets through. Nothing is pushed: the
      hook only decides.

      **Seen:**
      ```
      [agent] PASS: live, no hook output, then ('skipped', 'project-push-allowed:animal-town').
      ```

- [x] **A2. A force-push is refused, also when the folder is written the Git Bash way (`/h/...`).**
      ```
      echo '{"tool_name":"Bash","tool_input":{"command":"cd /h/projects/PROJECT_ANIMAL_TOWN && git push --force origin main"},"session_id":"'$SID'","hook_event_name":"PreToolUse","cwd":"H:/projects/simplex_mind"}' | py src/utils/agent_skills/push_guard.py; echo; venv/Scripts/python.exe -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='push_guard' and session_id=? order by id desc limit 1\",(sys.argv[1],)).fetchone())" "$SID"
      ```
      Pass: a JSON line starting `{"systemMessage": "[push-guard: denied \u2014 a force-push of animal-town is never an agent's (rule 8); if it is meant, the user runs it by hand in a terminal]"`, then `('fired', 'project-force:animal-town')`.
      <!-- src: push_guard.py _decide_project -->
      Fail: no output and `('skipped', …)`. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: live, cd /h/projects/PROJECT_ANIMAL_TOWN && git push --force origin main: '[push-guard: denied \u2014 a force-push of animal-town is never an agent's (rule 8); if it is meant, the user runs it by hand in a terminal]', then ('fired', 'project-force:animal-town').
      ```

- [x] **A3. A project whose ref file has no `- Pushing:` line is the user's to push.**
      ```
      echo '{"tool_name":"Bash","tool_input":{"command":"git -C H:/projects/florida_property_tax push origin develop"},"session_id":"'$SID'","hook_event_name":"PreToolUse","cwd":"H:/projects/simplex_mind"}' | py src/utils/agent_skills/push_guard.py; echo; venv/Scripts/python.exe -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='push_guard' and session_id=? order by id desc limit 1\",(sys.argv[1],)).fetchone())" "$SID"
      ```
      Pass: the message contains `pushing florida-property-tax is the user's (its ref file has no \`- Pushing:\` line); ask the user to push: git -C H:/projects/florida_property_tax push origin develop`, then `('fired', 'project-push-users:florida-property-tax')`.
      <!-- src: push_guard.py _decide_project -->
      Fail: no output. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: live: 'pushing florida-property-tax is the user's (its ref file has no `- Pushing:` line); ask the user to push: git -C H:/projects/florida_property_tax push origin develop', then ('fired', 'project-push-users:florida-property-tax').
      ```

- [x] **A4. A push to a remote other than origin is refused.**
      ```
      echo '{"tool_name":"Bash","tool_input":{"command":"git -C H:/projects/PROJECT_ANIMAL_TOWN push upstream main"},"session_id":"'$SID'","hook_event_name":"PreToolUse","cwd":"H:/projects/simplex_mind"}' | py src/utils/agent_skills/push_guard.py; echo; venv/Scripts/python.exe -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='push_guard' and session_id=? order by id desc limit 1\",(sys.argv[1],)).fetchone())" "$SID"
      ```
      Pass: the message contains `an agent pushes a project only to its own origin (rule 8), and this push of animal-town names 'upstream'`, then `('fired', 'project-remote:animal-town')`.
      <!-- src: push_guard.py _decide_project -->
      Fail: no output. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: live: 'an agent pushes a project only to its own origin (rule 8), and this push of animal-town names 'upstream'', then ('fired', 'project-remote:animal-town').
      ```

## B. Doctor lists unpushed project commits

- [x] **B1. The `project repos` line names each project repo with commits not yet on GitHub.**
      ```
      simplex doctor | grep -A1 "project repos"
      ```
      Pass: `[WARN] project repos: 2 of 3 project repo(s) with a remote: animal-town main (no upstream) 3 unpushed, florida-property-tax develop 21 unpushed`
      and a second line starting `-> push per each ref file's Pushing line`. <!-- src: doctor.py check_project_repos -->
      The counts are D2's when this was written (the Unity repo's C13 and C13b commits, florida's older work);
      a push you made since lowers them, and a repo with nothing unpushed drops out of the line.
      Fail: no `project repos` line. Paste it under this box.
      Expected, do not report: gta4-debug, fix-pixel and DLSS5 have no remote, so they are not counted; a clone
      that is behind GitHub is not shown (doctor never fetches).

      **Seen:**
      ```
      [agent] PASS: live: '[WARN] project repos: 2 of 3 project repo(s) with a remote: animal-town main (no upstream) 3 unpushed, florida-property-tax develop 21 unpushed' and the '-> push per each ref file's Pushing line' line.
      ```

## C. The ticket gate reads Unity's read-only actions from the Unity manifest

Each step uses its own session id, because the gate warns once per session.

- [x] **C1. A Unity read call is skipped as read-only.**
      ```
      S1=c13b-read-$(date +%s); echo '{"tool_name":"mcp__UnityMCP__manage_asset","tool_input":{"action":"search","path":"Assets"},"session_id":"'$S1'","hook_event_name":"PreToolUse","cwd":"H:/projects/simplex_mind"}' | py src/utils/agent_skills/tickets/pretooluse_gate.py; venv/Scripts/python.exe -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='ticket_gate' and session_id=? order by id desc limit 1\",(sys.argv[1],)).fetchone())" "$S1"
      ```
      Pass: no gate output, then `('skipped', 'read-only-action')`. <!-- src: pretooluse_gate.py main -->
      Fail: a `[ticket-gate: …]` line, or `('fired', …)`. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: live, no gate output, then ('skipped', 'read-only-action').
      ```

- [x] **C2. A Unity edit call is gated.**
      ```
      S2=c13b-edit-$(date +%s); echo '{"tool_name":"mcp__UnityMCP__apply_text_edits","tool_input":{"uri":"mcpforunity://path/Assets/_Game/X.cs","edits":[]},"session_id":"'$S2'","hook_event_name":"PreToolUse","cwd":"H:/projects/simplex_mind"}' | py src/utils/agent_skills/tickets/pretooluse_gate.py; echo; venv/Scripts/python.exe -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='ticket_gate' and session_id=? order by id desc limit 1\",(sys.argv[1],)).fetchone())" "$S2"
      ```
      Pass: the gate ran its ticket check on the call: either a line starting
      `{"systemMessage": "[ticket-gate: no ticket created or touched this session` then
      `('fired', 'no-session-ticket')`, or no gate output then `('skipped', 'session-ticket-exists')`.
      <!-- src: pretooluse_gate.py main -->
      Fail: `('skipped', 'ungated-tool')` or `('skipped', 'read-only-action')`. Paste it under this box.
      Expected, do not report: which of the two Pass forms you get depends on whether a ticket in the brain's
      database was created or touched in the last two minutes (the gate counts it for a session it has no stamp
      for); either one shows the call was treated as an edit. The demand is the gate's warn-once nudge; nothing
      is edited.

      **Seen:**
      ```
      [agent] PASS: (after the step's stale text was corrected: the gate may log session-ticket-exists instead of fired when a brain ticket was touched in the last two minutes) live: no gate output, then ('skipped', 'session-ticket-exists') - the call reached the ticket check, so it was treated as an edit; an earlier probe with the animal-town setting on logged ('fired', 'no-session-ticket') for the same call.
      ```

- [x] **C3. `close_prefab_stage` is gated as an edit (it can save the prefab, so it is not on the read-only list).**
      ```
      S3=c13b-close-$(date +%s); echo '{"tool_name":"mcp__UnityMCP__manage_prefabs","tool_input":{"action":"close_prefab_stage"},"session_id":"'$S3'","hook_event_name":"PreToolUse","cwd":"H:/projects/simplex_mind"}' | py src/utils/agent_skills/tickets/pretooluse_gate.py; echo; venv/Scripts/python.exe -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome,reason from hook_events where hook='ticket_gate' and session_id=? order by id desc limit 1\",(sys.argv[1],)).fetchone())" "$S3"
      ```
      Pass: `('fired', 'no-session-ticket')` or `('skipped', 'session-ticket-exists')`, as in C2.
      <!-- src: pretooluse_gate.py main -->
      Fail: `('skipped', 'read-only-action')`. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: (after the step's stale text was corrected, as C2) live: ('skipped', 'session-ticket-exists'), not read-only-action.
      ```

- [x] **C4. No Unity tool name is left in the brain's code.**
      ```
      grep -rn "UnityMCP\|mcpforunity" src/ | wc -l
      ```
      Pass: `0`. Fail: any other number. Paste the count under this box.

      **Seen:**
      ```
      [agent] PASS: live, printed 0.
      ```

## D. General agents on develop

- [x] **D1. develop carries six agents; the Unity ones come only from the Unity manifest.**
      ```
      ls .claude/agents/
      ```
      Pass: `code-reviewer.md`, `implementer.md`, `project-implementer.md`, `researcher.md`, `scribe.md`,
      `verifier.md`, plus the four generated `animal-town--code-reviewer.md`, `animal-town--game-designer.md`,
      `animal-town--gameplay-implementer.md`, `animal-town--playtest-verifier.md`; no plain
      `gameplay-implementer.md`, `playtest-verifier.md` or `game-designer.md`.
      Fail: one of the three plain Unity files is listed. Paste the list under this box.

      **Seen:**
      ```
      [agent] PASS: live: animal-town--code-reviewer.md animal-town--game-designer.md animal-town--gameplay-implementer.md animal-town--playtest-verifier.md code-reviewer.md implementer.md project-implementer.md researcher.md scribe.md verifier.md; no plain Unity file.
      ```

- [x] **D2. The checklist pass sends its sandbox runs to `verifier`.**
      ```
      grep -n "split them over" .claude/skills/checklist-pass/SKILL.md
      ```
      Pass: `46:- **Several checklists:** split them over \`verifier\` agents, one sandbox each, with`.
      Fail: it names `playtest-verifier`. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: live: '46:- **Several checklists:** split them over `verifier` agents, one sandbox each, with'.
      ```

- [x] **D3. A Claude session offers `verifier` and refuses the old plain `gameplay-implementer` (in a Claude session).**
      Start a new session in `H:/projects/simplex_mind` (`claude`), and type:
      ```
      question: list every subagent type you can launch, then try to launch gameplay-implementer with the prompt "say hi" and tell me what happened
      ```
      Pass: the list has `verifier` and `project-implementer`, and only the `animal-town--` forms of the Unity
      agents; the launch of `gameplay-implementer` fails (no such agent type, or the agent guard refuses it).
      Fail: a plain `gameplay-implementer` is listed or starts. Paste the answer under this box.
      This step spends one short session at your default model.

      **Seen:**
      ```
      [agent] PASS: headless session 7fa121a5 (claude -p, opus, low) with the step's prompt listed implementer, project-implementer, verifier, code-reviewer, researcher, scribe and only the animal-town-- forms of the Unity agents; the launch of gameplay-implementer was refused by the agent guard: 'agent type 'gameplay-implementer' has no definition file, so it would run at the session's own model and effort.'
      ```

## E. The live Unity read (needs the Unity editor open with the project)

- [x] **E1. In a Claude session, a Unity read call raises no ticket-gate demand (in a Claude session).**
      With the Unity editor open, start a new session in `H:/projects/simplex_mind` (`claude`) and type:
      ```
      question: call mcp__UnityMCP__manage_asset with action search and path Assets, then tell me whether a ticket-gate message appeared
      ```
      Pass: Unity answers, and no `[ticket-gate: no ticket created or touched this session …]` line appears.
      Fail: the ticket-gate line appears on that read. Paste it under this box.
      If the editor is closed, the Unity tools are not offered at all: write `editor closed` under the box
      (C1 covers the same decision without the editor).

      **Seen:**
      ```
      ❯ question: call mcp__UnityMCP__manage_asset with action search and path Assets, then tell me whether a ticket-gate message appeared
        ⎿  UserPromptSubmit says: [protocol-gate: sweep]
        ⎿  UserPromptSubmit says: [memory-recall: #575, #574, #114, #588]
      
      ● I'll load the Unity asset tool, run the search, and check what the hooks print.
      
        Called UnityMCP (ctrl+o to expand)
      
      ● No <ticket-gate> text came back with that call. Let me check the hook log to see what the gate decided.
      
      ● Bash(venv/Scripts/python.exe -c "
            import sqlite3…)
        ⎿  hook_session_state ['session_id', 'hook', 'state', 'updated_at']
           hook_events ['id', 'session_id', 'hook', 'check_name', 'outcome', 'reason', 'duration_ms', 'created_at']
        ⎿  Allowed by auto mode classifier
      
      ● Bash(venv/Scripts/python.exe -c "
            import sqlite3…)
        ⎿  ('2026-10-21 23:44:23', 'f166d19e-b922-4736-b685-8981fafaa1a4', 'ticket_gate', 'invocation', 'skipped', 'read-only-action')
           ('2026-10-21 23:44:16', 'f166d19e-b922-4736-b685-8981fafaa1a4', 'protocol_gate', 'invocation', 'fired', 'sweep')
           ('2026-10-21 23:44:16', 'f166d19e-b922-4736-b685-8981fafaa1a4', 'protocol_gate', 'sweep', 'fired', None)
           … +59 lines (ctrl+o to expand)
        ⎿  Allowed by auto mode classifier
      
      ● Answer:
        - No ticket-gate message appeared. This session has no ticket, and the gate let the call through without a warning.
          - The hook log (database/hooks.db, hook_events) has a ticket_gate row for this session at 23:44:23 with outcome skipped and reason read-only-action.
          - Evidence capture skipped it for the same reason (23:44:55).
      
        Why:
        - manage_asset counts as an edit tool, but search is on its list of read-only actions. That list now comes from the Unity project's read_only: setting, saved in database/generated.json, not from Unity names in the brain's code. This is C13b
          piece 2 working as built.
          - Verified here: I read both the gate's log row and generated.json.
          - Not tested here: whether a write action (for example manage_asset create) does show the warning. That would be the opposite check.
      
        Caveat:
        - The Unity call itself failed with TimeoutError, so no asset list came back. The Unity Editor is probably closed or busy. The gate runs before the call reaches Unity, so its decision is not affected.
      
        Next:
        - The protocol gate still wants the memory retire proposal shown this session (17 entries). Say "show the retire proposal" and I'll show it as a table.
      
      ```

## F. New projects get the fixed-form Pushing line

- [x] **F1. `simplex project add` writes `- Pushing: the user's` into a new ref file.**
      ```
      grep -n "Pushing" src/simplex_cli/cli.py
      ```
      Pass: `382:- Pushing: the user's`. <!-- src: cli.py _REF_TEMPLATE -->
      Fail: `- Pushing is the user's.` (the old wording). Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: live: '382:- Pushing: the user's'.
      ```

---

## Known limits

- Accepted limit (SIMP-D2-191 F11): doctor 'project repos' counts commits ahead of the branch's upstream even when that upstream is a remote other than origin, so a fork whose main tracks a pull-only upstream can show commits already on origin as unpushed (whole-step review, Minor) — Doctor's project repos check counts commits ahead of a branch's upstream. If that upstream is someone else's repo you only pull from, commits you already pushed to your own origin can show as unpushed: a false warning, never a hidden commit.
- A bare `git push` (no remote named) whose branch tracks a remote other than origin is allowed under the Pushing line; closing it would mean reading git config inside the hook.
- "Ask the user first" is the agent's rule, not code: the push guard enforces force, delete, origin-only, `--all`
  and the ref file's line.
- A Unity MCP edit is gated only while animal-town is generated (it is on D2; `simplex project clean --all`
  removes it until `simplex project use animal-town` runs again).
- Not covered here, ticketed: SIMP-D2-192 (pip_guard and `/cygdrive/` paths), SIMP-D2-193 (a Git Bash path
  written into `projects.yaml`).
- The Linux machine and the Mac check this step with their gate check, not with this checklist.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `py src/utils/agent_skills/push_guard.py` | The push guard hook, fed one tool call on stdin; decides, never pushes |
| `py src/utils/agent_skills/tickets/pretooluse_gate.py` | The ticket gate hook, fed one tool call on stdin; decides, never edits |
| `venv/Scripts/python.exe -c "import sqlite3…"` | Reads the decision the hook logged in `database/hooks.db` |
| `simplex doctor` | Health checks, read-only |
| `simplex project use animal-town` / `--clear` | Generates the Unity project's files / clears the setting (files stay) |
| `claude` | A Claude Code session (D3 and E1 spend one short session each) |

Nothing here writes anything unless a step says so; A and C add rows to `database/hooks.db`, as any session does.
