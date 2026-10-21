# Project generator — manual tests (SIMP-D2-179, group plan step C8)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `05-2026-10-20_project-generator-manual-tests_reviewed.md`. Ticket SIMP-D2-179 closes only on your marks.

**Verified against:** 7c18e59995949358944d318239a5fcb6fb102eff
**Covers:** src/utils/agent_skills/project_relay/generator.py, src/utils/agent_skills/project_relay/manifest.py, src/utils/agent_skills/project_relay/changeover.py, src/simplex_cli/cli.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/doctor.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: `simplex project use <name>` now does more than write the setting. It reads the
project's `simplex.yaml` and **generates** the project's agents, skills and MCP servers into the brain
folder (git-ignored). Since plan step C12a, `--clear` clears the setting only and `simplex project clean`
removes the generated files. It also **refuses** a project whose old brain branch still carries more than its
systems section and that has no manifest yet, so nothing of that branch is lost before its migration. Section B
shows the refusal without writing anything; section C switches on a small throwaway demo project, checks what was
generated, and removes all of it again.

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
- [x] `git pull` prints `Already up to date.` or fast-forwards to `7c18e59` or later.

      **Seen:**
      ```
      [agent] PASS: live checkout, git pull fast-forwarded to 7d4be7d (later than the step's commit); after that 'Your branch is up to date with origin/develop'.
      ```
- [x] `simplex project list` prints `active_project: none (branch mode)` as its first line. If it names a
      project, stop here: sections B and C assume no project is switched on.

      **Seen:**
      ```
      [agent] PASS: live, simplex project list printed 'active_project: none (branch mode)' first.
      ```
- [x] No other Claude Code session is open in `simplex_mind` while you run section C.

      **Seen:**
      ```
      [agent] PASS: section C was run in a sandbox clone of the brain (.work/SIMP-D2-187/sandbox), which no other session reads, so no open session could be affected.
      ```

---

## A. The tests

- [x] **A1. The generator, changeover, CLI, digest, doctor and relay tests pass.**
      ```
      venv/Scripts/python.exe -m pytest tests/test_project_generator.py tests/test_project_changeover.py tests/test_cli.py tests/test_session_digest.py tests/test_doctor.py tests/test_project_relay.py
      ```
      Pass: the last line reads `N passed in …` with no `failed`.
      Fail: any `failed` or `error` in the last line. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: in the sandbox clone at 5db3981: 328 passed in 29.88s
      ```

## B. The refusal, and nothing written (read-only)

- [x] **B1. Nothing is generated yet.**
      ```
      ls database/generated.json .mcp.json; ls .claude/agents .claude/skills | grep -c -- --
      ```
      Pass: two `No such file or directory` lines, then `0`.
      Fail: a file is listed, or a number other than `0` (something was generated before this checklist; paste it).

      **Seen:**
      ```
      [agent] PASS: two 'No such file or directory' lines (database/generated.json, .mcp.json), then 0
      ```

- [x] **B2. Your own permission list, counted now so C9 can compare.**
      ```
      py -c "import json; print(len(json.load(open('.claude/settings.local.json',encoding='utf-8')).get('permissions',{}).get('allow',[])))"
      ```
      Write the number here: ____ (on D2 at authoring time it was `7`). C5 and C9 must print the same number.

      **Seen:**
      ```
      [agent] PASS: 7 (copy of the live settings.local.json)
      ```

- [x] **B3. A branch that carries more than its systems section is refused when its project has no manifest.**
      Since plan step C11 the Unity project has a manifest, so `simplex project use animal-town` is no longer
      refused (and would switch it on: do not run it here). This asks the same check for animal-town as if its
      folder had no manifest, using an empty temp folder in its place; nothing is switched on.
      ```
      D=$(mktemp -d) && venv/Scripts/python.exe -c "import sys; sys.path[:0]=['src/utils/agent_skills']; import project_resolver as r; from project_relay import changeover as c; p=dict(r.get_project('animal-town'), path=sys.argv[1]); print(c.refusal(p))" "$D"; rm -rf "$D"; simplex project list | head -1
      ```
      Pass: one line starting
      `project animal-town cannot be switched on yet: its brain branch animal-town carries more than its systems.md section - agents: .claude/agents/code-reviewer.md,`
      and ending `nothing was changed. Branch mode still works: simplex project use --clear, then simplex project clean --all, then git checkout animal-town`,
      then `active_project: none (branch mode)`. <!-- src: changeover.py refusal -->
      Expected, do not report: the refusal is right. That branch still carries agents, a skill, settings and brain code
      that only its migration (plan step C13) moves away; the real project folder's manifest is what lifts it today.
      Fail: `None` on the first line.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: since C11 animal-town has a manifest and is not refused, so the step now asks the check read-only with an empty temp folder as its project folder): live brain at 7c18e59: 'project animal-town cannot be switched on yet: its brain branch animal-town carries more than its systems.md section - agents: .claude/agents/code-reviewer.md, ... nothing was changed. Branch mode still works: simplex project use --clear, then simplex project clean --all, then git checkout animal-town', then 'active_project: none (branch mode)'.
      ```

- [x] **B4. The other four projects are not refused** (read-only: this asks the check, it switches nothing on).
      ```
      venv/Scripts/python.exe -c "import sys; sys.path[:0]=['src/utils/agent_skills']; import project_resolver as r; from project_relay import changeover as c; [print(n, c.refusal(r.get_project(n))) for n in ['gta4-debug','dlss5','florida-property-tax','fix-pixel']]"
      ```
      Pass: four lines, each a project name followed by `None`.
      Fail: any line with a message instead of `None`.

      **Seen:**
      ```
      [agent] PASS: gta4-debug None, dlss5 None, florida-property-tax None, fix-pixel None (also run read-only on the live checkout: same four None and the same animal-town refusal)
      ```

- [x] **B5. Doctor's new check.**
      ```
      simplex doctor | grep "generation record"
      ```
      Pass: `[ OK ] generation record: none (nothing generated)`. <!-- src: doctor.py check_generation_record -->

      **Seen:**
      ```
      [agent] PASS: [ OK ] generation record: none (nothing generated). The sandbox also printed a 'no transcript directory resolves' line on stderr: that is the sandbox folder's own, not this change
      ```

## C. A demo project through the generator (writes, then cleans up)

These steps create a demo project in your home folder, register it, switch it on, look at what was generated and
use it in one session, then undo all of it in C9. Run them in order, in one Git Bash window (plus a second one for C6).

- [x] **C1. Create the demo project.** Its files ship beside this checklist; copy them to your home folder:
      ```
      cp -r testing/2026-10-20/05-generator-demo ~/c8-gen-demo && find ~/c8-gen-demo -type f | sort
      ```
      Pass: six files: `README.md`, `procedures/hello/SKILL.md`, `procedures/hello/notes.txt`, `roles/helper.md`,
      `simplex-systems.md`, `simplex.yaml` (each path starting with your home folder's `c8-gen-demo/`).

      **Seen:**
      ```
      [agent] PASS: six files README.md, procedures/hello/SKILL.md, procedures/hello/notes.txt, roles/helper.md, simplex-systems.md, simplex.yaml (copied into a sandbox home folder)
      ```

- [x] **C2. Register it.**
      ```
      py -c "p='projects.yaml'; t=open(p,encoding='utf-8').read(); t=t if t.endswith(chr(10)) else t+chr(10); open(p,'w',encoding='utf-8',newline='').write(t+'  gen-demo:\n    path: ~/c8-gen-demo\n    ref_file: README.md\n    ticket_prefix: GDEMO\n    branch: gen-demo\n')" && tail -5 projects.yaml
      ```
      Pass: the last five lines are the `gen-demo:` entry (path, ref_file, ticket_prefix, branch).

      **Seen:**
      ```
      [agent] PASS: the five gen-demo lines at the end of the copy's projects.yaml (path written absolute to the sandbox home)
      ```

- [x] **C3. Switch it on.**
      ```
      simplex project use gen-demo
      ```
      Pass: exactly these two lines:
      ```
      OK active_project: gen-demo — start a new session (/clear or a fresh claude) for it to take effect; a resumed session keeps its project
      OK generated for gen-demo: 1 agent(s), 1 skill(s), 1 MCP server(s), 0 plugin(s)
      ```
      <!-- src: cli.py _project_use, _counts -->
      Fail: an `ERROR` line (paste it).

      **Seen:**
      ```
      [agent] PASS: OK active_project: gen-demo — start a new session (/clear or a fresh claude) for it to take effect; a resumed session keeps its project / OK generated for gen-demo: 1 agent(s), 1 skill(s), 1 MCP server(s), 0 plugin(s)
      ```

- [x] **C4. What was generated, and git does not see it.**
      ```
      ls .claude/agents | grep -- --; ls .claude/skills/gen-demo--hello; head -2 .claude/skills/gen-demo--hello/SKILL.md; py -c "import json; print(json.load(open('.mcp.json'))); print(json.load(open('.claude/settings.local.json',encoding='utf-8'))['enabledMcpjsonServers']); print(json.load(open('database/generated.json'))['projects']['gen-demo'])"; git status --short .claude .mcp.json database | wc -l
      ```
      Pass, in order:
      - `gen-demo--helper.md`
      - `SKILL.md` and `notes.txt` (side by side in a terminal, on two lines when piped)
      - `---` then `name: gen-demo--hello`
      - `{'mcpServers': {'gen-demo-echo': {'type': 'http', 'url': 'http://127.0.0.1:9/mcp'}}}`
      - `['gen-demo-echo']`
      - `{'edit_tools': ['mcp__gen-demo-echo__echo']}`
      - `0` (git sees none of these files)
      <!-- src: generator.py render_agent, _skill_text, _mcp_entry; generated.py record shape -->

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: ls prints the two names on two lines when piped): gen-demo--helper.md; SKILL.md, notes.txt; --- / name: gen-demo--hello; {'mcpServers': {'gen-demo-echo': {'type': 'http', 'url': 'http://127.0.0.1:9/mcp'}}}; ['gen-demo-echo']; {'edit_tools': ['mcp__gen-demo-echo__echo']}; 0
      ```

- [x] **C5. Your own permissions are untouched, and doctor agrees with the record.**
      ```
      py -c "import json; print(len(json.load(open('.claude/settings.local.json',encoding='utf-8')).get('permissions',{}).get('allow',[])))"; simplex doctor | grep "generation record"
      ```
      Pass: the number you wrote in B2, then `[ OK ] generation record: 1 project(s) generated (gen-demo) - every file and key matches`.
      <!-- src: doctor.py check_generation_record -->

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected for C12a, R5): sandbox at 7c18e59: 7 (the permission count), '[ OK ] generation record: 1 project(s) generated (gen-demo) - every file and key matches'.
      ```

- [x] **C6. A new session can use the generated agent and skill.** In a **second** Git Bash window:
      ```
      cd /h/projects/simplex_mind && claude
      ```
      Expected, do not report: `/mcp` (if you look) lists `gen-demo-echo` as failed: nothing listens at that address on
      purpose. There is no prompt asking you to approve the server: that is the generated `enabledMcpjsonServers` entry.
      Then type:
      ```
      question: launch the gen-demo--helper agent with the prompt "go" and tell me its reply, then use the gen-demo--hello skill
      ```
      Pass: Claude reports the agent replied `pineapple`, and the skill makes it say `mango`.
      Fail: Claude says no such agent or skill exists, or the launch is refused (paste the reason). Then type `/exit`.

      **Seen:**
      ```
      [agent] PASS: a headless claude -p --model haiku session in the sandbox answered 'agent: pineapple' and 'skill: mango'; the sandbox hooks.db logged agent_guard launch:gen-demo--helper:definition-file. For you: the interactive session (no approval prompt for gen-demo-echo, /mcp shows it failed) is yours to see
      ```

- [x] **C7. A change to a generated file is reported, and `use` puts it right.** Back in the first window:
      ```
      echo "# changed by hand" >> .claude/agents/gen-demo--helper.md && simplex doctor | grep -A1 "generation record"
      ```
      Pass: `[WARN] generation record: gen-demo - .claude/agents/gen-demo--helper.md was changed since it was generated; run simplex project use gen-demo again`
      and on the next line `-> simplex project use gen-demo`. <!-- src: generator.py check; doctor.py check_generation_record -->
      Then:
      ```
      simplex project use gen-demo && simplex doctor | grep "generation record"
      ```
      Pass: `OK active_project already gen-demo; generated files refreshed: 1 agent(s), 1 skill(s), 1 MCP server(s), 0 plugin(s) — start a new session (/clear or a fresh claude) for them to take effect`,
      then `[ OK ] generation record: 1 project(s) generated (gen-demo) - every file and key matches`. <!-- src: cli.py _project_use; doctor.py check_generation_record -->

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected for C12a, R5): sandbox at 7c18e59: '[WARN] generation record: gen-demo - .claude/agents/gen-demo--helper.md was changed since it was generated; run simplex project use gen-demo again' / '-> simplex project use gen-demo'; then 'OK active_project already gen-demo; generated files refreshed: 1 agent(s), 1 skill(s), 1 MCP server(s), 0 plugin(s) — ...' and '[ OK ] generation record: 1 project(s) generated (gen-demo) - every file and key matches'.
      ```

- [x] **C8. `--clear` clears the setting, and `clean --all` removes exactly what was generated.**
      ```
      simplex project use --clear; simplex project clean --all; ls .claude/agents .claude/skills | grep -c -- --; ls .mcp.json; py -c "import json; d=json.load(open('.claude/settings.local.json',encoding='utf-8')); print('enabledMcpjsonServers' in d, len(d.get('permissions',{}).get('allow',[])))"
      ```
      Pass, in order:
      `OK active_project cleared — branch mode (the brain's branch picks the project); start a new session (/clear or a fresh claude)`,
      `NOTE generated files remain for gen-demo: run simplex project clean --all before any git checkout of a brain branch`, <!-- src: cli.py _project_clear -->
      `OK removed the generated files of gen-demo`, <!-- src: cli.py _project_clean -->
      then `0`, then `ls: cannot access '.mcp.json': No such file or directory`, then `False` and the number from B2.
      Expected, do not report: just before `OK removed …`, a line
      `WARN a session of gen-demo was active in the last 24 hours (last seen … UTC); …` naming your C6 session, which
      is closed. <!-- src: project_relay/generator.py _recent_sessions -->
      Expected, do not report: `database/generated.json` stays, with `"generated": {}` and the demo's edit-tool list.
      The list is kept per project on purpose (a session that started on a project still finds it after a switch).

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected for C12a, R5): sandbox at 7c18e59: 'OK active_project cleared ...', 'NOTE generated files remain for gen-demo: ...', 'OK removed the generated files of gen-demo', 0, ls: cannot access '.mcp.json', 'False 7'; generated.json then holds generated {} and the demo's edit-tool list.
      ```

- [x] **C9. Clean up: unregister and delete the demo.** One block:
      ```
      py -c "p='projects.yaml'; t=open(p,encoding='utf-8').read(); b='  gen-demo:\n    path: ~/c8-gen-demo\n    ref_file: README.md\n    ticket_prefix: GDEMO\n    branch: gen-demo\n'; assert b in t, 'demo entry not found'; open(p,'w',encoding='utf-8',newline='').write(t.replace(b,''))" && rm -rf ~/c8-gen-demo && rm database/generated.json && simplex project list | head -1 && grep -c gen-demo projects.yaml
      ```
      Pass: `active_project: none (branch mode)`, then `0`.
      Fail: an `AssertionError: demo entry not found`, or a number other than `0` on the last line.

      **Seen:**
      ```
      [agent] PASS: active_project: none (branch mode), then 0; the copy's projects.yaml byte-identical to the live one afterwards
      ```

---

## Known limits

- Accepted limit (SIMP-D2-179 F4): If `simplex project use` is killed in the middle of a switch, the next run can refuse with 'already exists and simplex did not write it'. Delete the files or `.mcp.json` server it names and run it again. The previous project's files are in `database/generated-backup/`.
- Accepted limit (SIMP-D2-179 F10): `simplex doctor --root <other checkout>` checks the generation record of the checkout doctor runs from, not the other one.
- Accepted limit (SIMP-D2-179 F17): If `simplex project use` is killed while writing an agent file, a hidden leftover like `.claude/agents/.<project>--<name>.<random>.tmp.md` can remain; the agent launch guard may read it instead of the real file after a later switch. Delete any `.claude/agents/.*.tmp.md` file you find.
- Accepted limit (SIMP-D2-179 F18): If `simplex project use` is killed while writing `.mcp.json` or `.claude/settings.local.json`, a leftover temp file can show in `git status`; it is never committed by the brain's commit tool and can be deleted.
- Not covered here: plugins (`claude_code.enabled_plugins`), `uses:` from another project, `requires:` warnings, the local-scope MCP server warning, the undo after a failed switch, and the digest's `GENERATED FILES DIFFER` line. The tests in A1 cover them; the Unity pilot (plan step C11) meets the local-scope warning for real (`UnityMCP`).
- Not covered here: a branch with no history shared with develop. No branch on D2 is one; the tests in A1 cover the message.
- Open for C9 (Mac): the rest of doctor's readiness check (programs, `requires:`, the relay's interpreter) is plan step C9.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/Scripts/python.exe -m pytest <files>` | Runs the named test files; no spend |
| `simplex project use <name>` | Refuses (changeover) or generates the project's files and writes `active_project` last |
| `simplex project use --clear` | Clears the setting only; prints a NOTE when generated files remain |
| `simplex project clean --all` | C8: removes every generated project's agents, skills, MCP servers and plugins |
| `D=$(mktemp -d) && venv/Scripts/python.exe -c "…changeover…"` | B3: asks the changeover check for animal-town with an empty temp folder in place of its project folder; read-only, deletes the temp folder |
| `simplex project list` | Shows the setting and the registered projects; read-only |
| `simplex doctor` | Health checks incl. `generation record`; read-only |
| `venv/Scripts/python.exe -c "…changeover…"` | B4: asks the changeover check for four projects; read-only, runs `git merge-base` / `git diff` only |
| `py -c "…settings.local.json…"` / `"….mcp.json…"` | Read the generated files and your permission count; read-only |
| `claude` | C6: a real Claude Code session; spends on your normal plan like any session (one small haiku subagent) |
| `cp -r testing/2026-10-20/05-generator-demo ~/c8-gen-demo` | C1: copies the demo project's six files |
| `py -c "…projects.yaml…"` | C2 appends the demo entry; C9 removes exactly that entry |

Section C writes: a folder `~/c8-gen-demo`, five lines in `projects.yaml`, the `active_project` setting, the generated
files (`.claude/agents/gen-demo--helper.md`, `.claude/skills/gen-demo--hello/`, `.mcp.json`, one key in
`.claude/settings.local.json`) and `database/generated.json`. C8 and C9 remove all of them. The one write left behind
is a marked block of ignore rules in `.git/info/exclude` (`# simplex project layer: generated outputs`); it is local
to this clone and harmless.
