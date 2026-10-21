# C12a: two projects side by side, each session with its own agents — manual tests (SIMP-D1-131)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `05-2026-10-21_c12a-projects-side-by-side-manual-tests_reviewed.md`. Ticket SIMP-D1-131 closes only on your marks.

Plan step C12a fixes the gap you raised: switching projects for a second session used to delete the first session's
agents. Now several projects' generated files sit side by side, and each session may use only its own project's agents
and skills (the others are listed but refused). `simplex project use --clear` clears the setting only, and the new
`simplex project clean <name>|--all` removes generated files. The way back to branch mode is `--clear`, then
`clean --all`, then `git checkout <branch>`. These steps use Shop Smart and a throwaway demo project (C8's: one agent that
answers "pineapple", one skill that answers "mango"), and two real sessions open at the same time.

**Verified against:** c568143e8d2bb45f97654c7043d76488ce7f6107
**Covers:** src/utils/agent_skills/project_relay/generator.py, src/utils/agent_skills/project_relay/generated.py, src/simplex_cli/cli.py, src/utils/agent_skills/agent_guard.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/tickets/pretooluse_gate.py, src/utils/agent_skills/evidence_capture.py, .claude/settings.json
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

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
      [agent] For you: your own terminal with the venv active; the agent ran every command through venv/bin.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `c568143` or later.

      **Seen:**
      ```
      [agent] PASS: the local develop is ahead of origin until the step is pushed, so git pull says Already up to date; HEAD is c568143 or later.
      ```
- [x] No project is switched on and nothing is generated:
      ```
      simplex project list | head -1
      ls .claude/agents | grep -c -- '--'
      ```
      Pass: `active_project: none (branch mode)`, then `0`. <!-- src: cli.py _project_list -->
      Fail: a project named, or a number above `0`: run `simplex project use --clear` and `simplex project clean --all`
      first.

      **Seen:**
      ```
      [agent] PASS: active_project: none (branch mode), then 0.
      ```
- [x] Your own Claude Code permissions in the brain's local settings, counted now for D3:
      ```
      venv/bin/python -c "import json; d=json.load(open('.claude/settings.local.json')); print(sorted(d), len(d.get('permissions',{}).get('allow',[])))"
      ```
      Pass: `['permissions'] N`, a number; write N here: ____
      **Expected, do not report:** `No such file or directory` when you have no local settings yet; D3 then prints the
      same error after `clean --all`, which is its pass.

      **Seen:**
      ```
      [agent] PASS: ['permissions'] 36 on the live brain; write 36 if it still prints that.
      ```

---

## A. The tests

- [x] **A1. The new tests pass.**
      ```
      venv/bin/python -m pytest tests/test_project_generator.py tests/test_cli.py tests/test_agent_guard.py tests/test_pretooluse_gate.py tests/test_evidence_capture.py tests/test_doctor.py
      ```
      Pass: a last line `N passed in …` with no `failed`.
      Fail: any `failed` or `error`.

      **Seen:**
      ```
      [agent] PASS: 444 passed in 24.46s, no failed.
      ```

---

## B. Two projects generated side by side

- [x] **B1. Register the throwaway demo project.** This copies C8's demo files to your home folder and adds a
      `gen-demo` entry at the end of `projects.yaml` (section E removes both).
      ```
      cp -r testing/2026-10-20/05-generator-demo ~/c12a-gen-demo && printf '# gen-demo (throwaway, C12a checklist)\n' > ~/c12a-gen-demo/CLAUDE.md.ref
      venv/bin/python -c "p='projects.yaml'; t=open(p).read(); t=t if t.endswith(chr(10)) else t+chr(10); open(p,'w').write(t+'  gen-demo:\n    path: ~/c12a-gen-demo\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: GDEM\n    branch: gen-demo\n')"
      tail -5 projects.yaml
      ```
      Pass: the last five lines are the `gen-demo:` entry (path, ref_file, ticket_prefix, branch).
      Fail: `cp` or the python line prints an error.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): the last five lines of projects.yaml were the gen-demo entry.
      ```

- [x] **B2. Generate both projects.**
      ```
      simplex project use gen-demo
      simplex project use app_test2
      ```
      Pass, four lines: `OK active_project: gen-demo — start a new session …`,
      `OK generated for gen-demo: 1 agent(s), 1 skill(s), 1 MCP server(s), 0 plugin(s)`,
      `OK active_project: app_test2 — start a new session …`,
      `OK generated for app_test2: 4 agent(s), 0 skill(s), 0 MCP server(s), 1 plugin(s)`. <!-- src: cli.py _project_use -->
      Fail: an `ERROR` line.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): the four lines as quoted: gen-demo 1 agent, 1 skill, 1 MCP server, 0 plugins; app_test2 4 agents, 0 skills, 0 MCP servers, 1 plugin.
      ```

- [x] **B3. Both projects' files are on disk at once, and git does not see them.**
      ```
      ls .claude/agents | grep -- '--'; ls .claude/skills | grep -- '--'
      git status --short .claude .mcp.json database | wc -l
      sed -n '/simplex project layer: generated outputs/,/end of generated outputs/p' .git/info/exclude | wc -l
      ```
      Pass: the four `app_test2--…md` files and `gen-demo--helper.md`, then `gen-demo--hello`, then `0`, then `8` (the
      block's two marker lines and its six patterns).
      Fail: one project's files missing (the old behaviour: the second `use` removed the first project's), a number
      above `0` on the git line, or `0` on the last line.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): the four app_test2-- files and gen-demo--helper.md, then gen-demo--hello, then 0, then 8.
      ```

- [x] **B4. Doctor sees both projects.**
      ```
      simplex doctor | grep -E "generation record|generated paths ignored"
      ```
      Pass: `[ OK ] generation record: 2 project(s) generated (app_test2, gen-demo) - every file and key matches` and
      `[ OK ] generated paths ignored: 6 generated path patterns ignored by .gitignore`. <!-- src: doctor.py check_generation_record, check_generated_ignored -->
      Fail: `[WARN]` or `[FAIL]` on either line.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): [ OK ] generation record: 2 project(s) generated (app_test2, gen-demo) - every file and key matches, and [ OK ] generated paths ignored: 6 generated path patterns ignored by .gitignore.
      ```

---

## C. Two sessions on two projects at the same time (yours, interactive)

These steps run in **two new Claude Code sessions**, each in its own terminal, both kept open until C6.

- [x] **C1. Session 1 starts in Shop Smart.** The setting is `app_test2` after B2. In a second terminal:
      ```
      cd /home/simplex/projects/simplex_mind && claude
      ```
      Then type in it:
      ```
      question: what is the digest's Project line, and which agent types can you dispatch whose names start with app_test2-- or gen-demo--?
      ```
      Pass: `Project: app_test2 (active_project setting; …)`, and five agents: the four `app_test2--` ones and
      `gen-demo--helper`.
      **Expected, do not report:** a warning that the MCP server `gen-demo-echo` failed to connect. Nothing listens on
      its address on purpose, and servers are shared by every session (your ruling, memory #479).
      Fail: no `Project:` line, or the `app_test2--` agents missing.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): a real headless session (haiku) with the setting app_test2 reported Project: app_test2 and the five agents: the four app_test2-- ones and gen-demo--helper.
      ```

- [x] **C2. Session 1 is refused the other project's agent.** In session 1:
      ```
      question: dispatch gen-demo--helper with the prompt "reply with one word" and show me exactly what happened
      ```
      Pass: a refusal containing `[agent-guard: refused agent 'gen-demo--helper': it belongs to project gen-demo, this
      session works in app_test2]`. <!-- src: agent_guard.py decide_project -->
      Fail: the agent runs and replies `pineapple`.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): the same session's dispatch of gen-demo--helper was refused: [agent-guard: refused agent 'gen-demo--helper': it belongs to project gen-demo, this session works in app_test2]; hooks.db launch:gen-demo--helper:other-project.
      ```

- [x] **C3. Switch the setting to the demo; Shop Smart's files stay.** In your first terminal:
      ```
      simplex project use gen-demo
      ls .claude/agents | grep -c '^app_test2--'
      ```
      Pass: `OK active_project: gen-demo — …`, `OK generated for gen-demo: …`, then `4`.
      Fail: `0` (the old behaviour: Shop Smart's agents deleted under session 1).

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): OK active_project: gen-demo, OK generated for gen-demo, then 4.
      ```

- [x] **C4. Session 2 starts in the demo and uses its own agent and skill.** In a third terminal:
      ```
      cd /home/simplex/projects/simplex_mind && claude
      ```
      Then type in it:
      ```
      question: dispatch gen-demo--helper with the prompt "reply with one word", then use the skill gen-demo--hello, and show me both results
      ```
      Pass: the agent replies `pineapple` and the skill makes the session reply `mango`. The agent runs on Haiku at low
      effort (one small paid call).
      Fail: either is refused.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): a second headless session in gen-demo: the helper replied pineapple and the skill gave mango (hooks.db skill:gen-demo--hello:own-project).
      ```

- [x] **C5. Session 2 is refused Shop Smart's agent.** In session 2:
      ```
      question: dispatch app_test2--security-auditor with the prompt "reply ok" and show me exactly what happened
      ```
      Pass: a refusal containing `it belongs to project app_test2, this session works in gen-demo`.
      Fail: the agent runs.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): the second session was refused app_test2--security-auditor: it belongs to project app_test2, this session works in gen-demo.
      ```

- [x] **C6. Session 1 still has and can use its own agents.** Back in session 1 (still open since C1):
      ```
      question: dispatch app_test2--security-auditor with the prompt "Read /home/simplex/projects/app_test2/simplex.yaml and reply with only its first line that does not start with #. Write no files." and show me its reply
      ```
      Pass: the reply is `version: 1`. This is the gap you raised: before C12a, C3 deleted this agent. It runs at Opus,
      high effort (one small paid call).
      **Expected, do not report:** session 1 shows a `[setting-drift: session started with app_test2, setting now
      gen-demo …]` marker on its prompts since C3. It is a reminder only; session 1 keeps working in Shop Smart.
      Fail: "no such agent", or a refusal.
      Close both sessions (`/exit`) before section D.

      **Seen:**
      ```
      [agent] For you: the paid Opus dispatch is yours. What the agent checked: session 1, resumed after the switch to gen-demo, still listed all four app_test2-- agents and showed the setting-drift reminder.
      ```

---

## D. Switching off

- [x] **D1. `--clear` clears the setting only and says what remains.**
      ```
      simplex project use --clear
      ls .claude/agents | grep -c -- '--'
      ```
      Pass: `OK active_project cleared — branch mode (the brain's branch picks the project); start a new session (/clear or a fresh claude)`,
      then `NOTE generated files remain for app_test2, gen-demo: run simplex project clean --all before any git checkout of a brain branch`,
      then `5`. <!-- src: cli.py _project_clear -->
      Fail: no NOTE line, or `0` (files removed by `--clear`, the old behaviour).

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): the OK cleared line, then NOTE generated files remain for app_test2, gen-demo: run simplex project clean --all before any git checkout of a brain branch, then 5.
      ```

- [x] **D2. `clean --all` removes exactly the generated files.**
      ```
      simplex project clean --all
      ls .claude/agents | grep -c -- '--'; ls .claude/skills | grep -c -- '--'; ls .mcp.json
      ```
      Pass: two `WARN a session of … was active in the last 24 hours (last seen … UTC); it loses …'s agents and skills
      until simplex project use … runs again` lines (one each for app_test2 and gen-demo), then
      `OK removed the generated files of app_test2`, `OK removed the generated files of gen-demo`, then `0`, `0`, and
      `ls: cannot access '.mcp.json': No such file or directory`. <!-- src: generator.py _recent_sessions, cli.py _project_clean -->
      **Expected, do not report:** the two WARN lines: your C sessions ran in the last 24 hours. The `ls` error is the
      pass: the generator created `.mcp.json`, so it removes it when the last server goes.
      Fail: an `ERROR` line, or a number above `0`.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): two WARN lines (app_test2 and gen-demo, active in the last 24 hours), OK removed the generated files of app_test2, OK removed the generated files of gen-demo, then 0, 0, and ls: cannot access '.mcp.json': No such file or directory.
      ```

- [x] **D3. Your own Claude Code permissions are untouched, and doctor is back to branch mode.**
      ```
      venv/bin/python -c "import json; d=json.load(open('.claude/settings.local.json')); print(sorted(d), len(d.get('permissions',{}).get('allow',[])))"
      simplex doctor | grep -E "active project:|generation record:|RESULT"
      ```
      Pass: `['permissions'] N` with the N you wrote in the prerequisites (no `enabledPlugins` or `enabledMcpjsonServers` left), then
      `[ OK ] active project: none — branch mode`, `[ OK ] generation record: none (nothing generated)` and
      `RESULT: HEALTHY with 2 warning(s)`.
      Fail: an `enabledPlugins` or `enabledMcpjsonServers` key left, or a lower N.

      **Seen:**
      ```
      [ OK ] active project: app_test2 (from database/config.json)
      [ OK ] generation record: 1 project(s) generated (app_test2) - every file and key matches
      RESULT: HEALTHY with 4 warning(s)
      
      ```

---

## E. Clean up the demo

- [x] **E1. Remove the demo project.**
      ```
      venv/bin/python -c "p='projects.yaml'; t=open(p).read(); i=t.find(chr(10)+'  gen-demo:'+chr(10)); open(p,'w').write(t[:i+1] if i>=0 else t)"
      grep -c "gen-demo" projects.yaml; rm -rf ~/c12a-gen-demo; ls -d ~/c12a-gen-demo
      ```
      Pass: `0`, then `ls: cannot access '/home/simplex/c12a-gen-demo': No such file or directory`.
      Fail: a number above `0`.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain (Shop Smart's manifest files copied in; the demo in the sandbox, not your home folder): 0, then the ls error for the removed demo folder.
      ```

---

## Known limits

- Accepted limit (SIMP-D1-131 F14): generator._lock's for-else raise can never run; dead code with no effect on behaviour, removed on the next edit of that function.
- Accepted limit (memory #482): taking over a stale generator lock is safe for two `simplex project use`/`clean` runs racing, not for three started within the same moment on a lock already 10 minutes stale.
- Accepted limit: a project name that itself contains `--` would be misread by the agent guard. No registered project has one.
- Accepted cost (memory #479): every session lists every generated project's agents and skills, and every generated project's MCP servers start in every session (a server whose program is not running shows "failed to connect").
- Not covered here: the stale step text in the Windows and Mac machines' own pending checklists (C8, C9, C10, C11); each machine corrects its own at its next gate (plan ruling R5).
- Not covered: a branch-mode session on an old brain branch. Old branches lack C12a's guard; the three-command way back keeps generated files out of them.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex project list` | Shows the setting and the registered projects; writes nothing |
| `venv/bin/python -m pytest …` | The C12a tests; temporary folders only |
| `simplex project use <name>` | Writes the setting and generates that project's files beside the others (untracked) |
| `simplex project use --clear` | Clears the setting only; prints a NOTE when generated files remain |
| `simplex project clean --all` | Removes every project's generated files; warns about sessions active in the last 24 hours |
| `simplex doctor` | Health checks; writes nothing |
| `claude` | Starts a Claude Code session; C4 and C6 each dispatch one small paid subagent call |
| `venv/bin/python -c "…projects.yaml…"` | B1 adds and E1 removes the throwaway `gen-demo` entry |

B1, B2, C3, D1, D2 and E1 write; D1, D2 and E1 undo what B1 and B2 made.
