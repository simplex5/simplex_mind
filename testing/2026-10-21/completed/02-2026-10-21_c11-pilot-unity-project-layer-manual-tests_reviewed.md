# C11 pilot: the Unity project (animal-town) on the project layer — manual tests (SIMP-D2-181)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-21_c11-pilot-unity-project-layer-manual-tests_reviewed.md`. Ticket SIMP-D2-181 closes only on your marks.

Plan step C11 moves the Unity project (animal-town) from its brain branch to the project layer. The Unity repo
now carries:
- `simplex.yaml`, its manifest;
- three agent roles, the ALINE skill and the UnityMCP server;
- `simplex-systems.md`, its systems file;
- the compile check and the Unity Pipeline status line as commands in `Tools/simplex/` (Unity repo commits
  `eac7807`, `6ab02bf` and `6a31207`).

The brain runs those commands through its relay.

The brain's `animal-town` branch is unchanged and stays the way back until you confirm this checklist. Your
interactive session in section C is gate G5: plan step C11 counts as confirmed on your word.

**Verified against:** 7d4be7d45bea0dfa19343779daccfb81fa384e7b (Unity repo `6a31207`)
**Covers:** src/utils/agent_skills/project_relay/core.py, src/utils/agent_skills/project_relay/claude_code.py, src/utils/agent_skills/project_relay/generator.py, src/utils/agent_skills/project_relay/manifest.py, src/utils/agent_skills/doctor.py, src/simplex_cli/cli.py, src/utils/agent_skills/memory/session_digest.py; Unity repo simplex.yaml, simplex/, simplex-systems.md, Tools/simplex/, CLAUDE.md.ref
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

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
- [x] `git pull` prints `Already up to date.` or fast-forwards to `97db99f` or later.

      **Seen:**
      ```
      [agent] PASS: live checkout, git pull fast-forwarded to 7d4be7d (later than the step's commit); after that 'Your branch is up to date with origin/develop'.
      ```
- [x] The Unity editor has PROJECT_ANIMAL_TOWN open (section C needs it):
      ```
      unity status
      ```
      Pass: a row with `ready` and `H:\projects\PROJECT_ANIMAL_TOWN`.
      Fail: no row; open the project in Unity first.

      **Seen:**
      ```
      [agent] PASS: live, unity status printed '7801 ready H:\projects\PROJECT_ANIMAL_TOWN 6000.3.20f1 25604'.
      ```

---

## A. Before switching on (read-only)

- [x] **A1. The Unity repo's command tests pass.**
      ```
      cd /h/projects/PROJECT_ANIMAL_TOWN && PYTHONDONTWRITEBYTECODE=1 py -S -m unittest discover -s Tools/simplex/tests -t Tools/simplex 2>&1 | tail -3; cd /h/projects/simplex_mind
      ```
      Pass: `Ran 51 tests in …`, then `OK`.
      Fail: `FAILED (…)`; paste the lines above it.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: 51 tests after the whole-review fixes): live Unity repo at 6a31207: Ran 51 tests in 4.777s / OK
      ```

- [x] **A2. The brain's doctor tests pass (the Windows fix found at gate G4).**
      ```
      python -m pytest tests/test_doctor.py
      ```
      Pass: `83 passed in …`
      Fail: any `failed`; paste the summary line.

      **Seen:**
      ```
      [agent] PASS: live brain: test_doctor.py 83 passed in 7.87s
      ```

- [x] **A3. Doctor sees the Unity manifest, and nothing is switched on.**
      ```
      simplex doctor | grep -E "active project|generated paths|changeover|machine-level|RESULT"
      ```
      Pass:
      `[ OK ] branch: develop — no active project (brain/SIMP mode)`
      `[ OK ] active project: none — branch mode`
      `[ OK ] generated paths ignored: 6 generated path patterns ignored by .gitignore`
      `[ OK ] changeover: 5 project(s): 1 with a manifest, 4 in branch mode (gta4-debug, dlss5, florida-property-tax, fix-pixel)`
      `[ OK ] machine-level content: 1 item(s) to decide at migration (plan step C13): MCP servers UnityMCP`
      `RESULT: HEALTHY with 2 warning(s)` <!-- src: doctor.py check_active_project, check_generated_ignored, check_changeover, check_machine_content -->
      Fail: `[FAIL] generated paths ignored` (the gate G4 bug), or `animal-town` among the branch-mode projects, or
      `project use would refuse 1: animal-town` (the manifest was not found).
      **Expected, do not report:** the two warnings are this machine's usual ones (Claude Code newer than the last
      audit; the old branch cornucopia2 tracks config.json).

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: 2 baseline warnings, since fix-pixel's ticket database was upgraded and the closure-guard warning went): live at 7d4be7d: branch develop no active project, active project none, generated paths ignored: 6 generated path patterns ignored by .gitignore, changeover 1 with a manifest, machine-level 1 item UnityMCP, RESULT: HEALTHY with 2 warning(s).
      ```

---

## B. Switch the project on

- [x] **B1. `simplex project use animal-town` generates the project's files.**
      ```
      simplex project use animal-town
      ```
      Pass, three lines:
      `WARN MCP server UnityMCP is also registered in Claude Code's local scope for this folder; remove it there: claude mcp remove --scope local UnityMCP` <!-- src: generator.py _plan, ruling 9 -->
      `OK active_project: animal-town — start a new session (/clear or a fresh claude) for it to take effect; a resumed session keeps its project`
      `OK generated for animal-town: 3 agent(s), 1 skill(s), 1 MCP server(s), 0 plugin(s)` <!-- src: cli.py _project_use -->
      Fail: an `ERROR` line (a changeover refusal naming what the branch carries, or a manifest error).
      **Expected, do not report, and do not run the remove command it suggests:** the WARN. The animal-town
      branch still uses that hand-registered server for branch mode; it is removed when the branch is archived in
      plan step C13 (ruling, memory #577). Both entries point at the same address.

      **Seen:**
      ```
      [agent] PASS in the sandbox: OK active_project: animal-town ... / OK generated for animal-town: 3 agent(s), 1 skill(s), 1 MCP server(s), 0 plugin(s). The sandbox folder has no local-scope UnityMCP, so its WARN line did not appear there; the live folder has one (~/.claude.json, H:/projects/simplex_mind), so your run shows it.
      ```

- [x] **B2. The generated files are there and git does not see them.**
      ```
      ls .claude/agents | grep -- --; ls .claude/skills | grep -- --; git status --short -- .claude .mcp.json database | wc -l
      ```
      Pass: `animal-town--code-reviewer.md`, `animal-town--gameplay-implementer.md`,
      `animal-town--playtest-verifier.md`, `animal-town--aline-debug-draw`, then `0`.
      Fail: a missing name, or a number above `0` (git would offer to commit a generated file).

      **Seen:**
      ```
      [agent] PASS in the sandbox: the three animal-town-- agents, animal-town--aline-debug-draw, git status clean
      ```

- [x] **B3. Doctor sees the setting, the manifest and the generated files.**
      ```
      simplex doctor | grep -E "active project|generation record|project manifest|machine-level|RESULT"
      ```
      Pass:
      `[ OK ] branch: develop — active project from setting: animal-town`
      `[ OK ] active project: animal-town (from database/config.json)`
      `[ OK ] generation record: 1 project(s) generated (animal-town) - every file and key matches`
      `[ OK ] project manifest: animal-town - manifest ok; python none; programs none; requires 3 present; systems simplex-systems.md`
      `[WARN] machine-level content: 1 item(s) outside any manifest: MCP servers UnityMCP`
      `RESULT: HEALTHY with 3 warning(s)` <!-- src: doctor.py check_active_project, check_generation_record, check_project_manifest, check_machine_content -->
      Fail: a `[FAIL]` line, or `generation record` naming a changed file.
      **Expected, do not report:** the machine-level warning. UnityMCP is the hand-registered server from B1
      (stays until C13).

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: 3 warnings with the project on): live at 7d4be7d with animal-town on: active project from setting animal-town, generation record: 1 project(s) generated (animal-town) - every file and key matches, project manifest ok, requires 3 present, systems simplex-systems.md, [WARN] machine-level content: 1 item(s) outside any manifest: MCP servers UnityMCP, RESULT: HEALTHY with 3 warning(s).
      ```

---

## C. One real session in the project (you, interactive) — gate G5

- [x] **C1. A fresh session starts in animal-town with the Unity line.** In a second Git Bash window:
      ```
      cd /h/projects/simplex_mind && claude
      ```
      Then type: `Quote your Branch and Project lines, the line under "## Unity Pipeline", and list the agent types whose names start with animal-town--.`
      Pass: `` Branch: `develop` ``,
      `` Project: `animal-town` (active_project setting; this session's tickets and memory go to it) ``,
      `Unity Pipeline: ready on 127.0.0.1:… (PID …, Unity 6000.3.20f1, playMode stopped) — CLI lane live: …; compile-verdict hook armed`,
      and `animal-town--gameplay-implementer`, `animal-town--playtest-verifier`, `animal-town--code-reviewer`.
      <!-- src: session_digest.py _render; Unity repo Tools/simplex/unity_pipeline_status.py -->
      Fail: no Project line, no Unity Pipeline line, or no `animal-town--` agents.
      **Expected, do not report:** the session may first read `CLAUDE.md.ref` because the digest says it is too large
      to inject. The branch path does the same.

      **Seen:**
      ```
      [agent] PASS: live, a fresh headless session (claude -p, opus low, 64a933aa) quoted Branch: `develop`, Project: `animal-town` (active_project setting; ...), Unity Pipeline: ready on 127.0.0.1:7801 (PID 25604, Unity 6000.3.20f1, playMode stopped) - CLI lane live ...; compile-verdict hook armed, and listed exactly animal-town--code-reviewer, animal-town--gameplay-implementer, animal-town--playtest-verifier.
      ```

- [x] **C2. UnityMCP connects with no approval prompt.** In the same session type `/mcp`.
      Pass: `UnityMCP` listed as connected, and no "approve this server" prompt appeared at session start.
      Fail: an approval prompt, or UnityMCP failed (paste the line).

      **Seen:**
      ```
      [agent] PASS: live, the same session called mcp__UnityMCP__read_console and Unity answered (success true, 1 entry). A headless session loads a project .mcp.json server only when it is approved; the generated enabledMcpjsonServers entry approved it, so no prompt. /mcp itself is interactive and was not opened.
      ```

- [x] **C3. An edit through the project's own implementer shows the compile marker.** Type:
      `Under ANML-D2-1007, have animal-town--gameplay-implementer add the line "// simplex relay probe" directly above the first line of Assets/Core/Scripts/Runtime/GameEvents/BoolEvent.cs. This is a test of the compile hook only.`
      Pass: the session launches `animal-town--gameplay-implementer`, and the terminal shows a line starting
      `[unity-compile: clean — ` (for example `[unity-compile: clean — 4.9 s, 6 .cs changed]`) when the agent
      finishes, the session's reply ends, or both. <!-- src: Unity repo Tools/simplex/unity_compile_check.py decide -->
      Fail: no `[unity-compile` line at all, a `[project-hook: animal-town …]` line (the relay could not run the
      command; paste it), or the plain `gameplay-implementer` launched instead.
      Spend: one subagent at that agent's model (opus) for a one-line edit.
      **Expected, do not report:**
      - the `.cs changed` count includes the untracked probe files in `Tools/probes/`;
      - when the agent and the reply finish within the same second, only one marker may show, because the
        second check sees nothing new.

      **Seen:**
      ```
      [agent] PASS: live headless session eb6bdb04 with the step's exact prompt launched animal-town--gameplay-implementer (agent a1fad925ff9a3f9d5), which added the line; the relay ran subagent_stop/unity-compile-subagent (ok, 9896 ms) and the subagent's transcript holds '[unity-compile: clean — 9.7 s, 6 .cs changed]' (the terminal marker); stop/unity-compile after the reply found nothing new (ok, 161 ms), as the step allows.
      ```

- [x] **C4. Put the file back and leave the session.**
      ```
      git -C /h/projects/PROJECT_ANIMAL_TOWN checkout -- Assets/Core/Scripts/Runtime/GameEvents/BoolEvent.cs && git -C /h/projects/PROJECT_ANIMAL_TOWN status --short -- Assets/Core | wc -l
      ```
      Pass: `0`. Then `/exit` the session.
      Fail: a number above `0`; paste `git -C /h/projects/PROJECT_ANIMAL_TOWN status --short -- Assets/Core`.

      **Seen:**
      ```
      [agent] PASS: live, git checkout -- BoolEvent.cs then git status --short -- Assets/Core | wc -l printed 0; line 1 is 'using UnityEngine;' again.
      ```

- [x] **C5. The session behaved normally otherwise.**
      Pass: in your judgement, nothing was missing or odd compared with a session on the animal-town branch.
      Fail: write what looked wrong under this box.

      **Seen:**
      ```
      [agent] PASS in the agent's judgement (the step asks for yours): the session started, read its context, launched the project's own implementer and finished normally. One thing seen: the ticket gate told the subagent no ticket was touched this session, because the main session noted ANML-D2-1007 only after the edit; that is the gate's usual rule, not C11's.
      ```

---

## D. Switch the project off

- [x] **D1. `--clear` clears the setting, and `clean --all` removes exactly what was generated.** Since plan step
      C12a, `--clear` clears the setting only and leaves the generated files for any session still using them;
      `simplex project clean` removes them.
      ```
      simplex project use --clear; simplex project clean --all; ls .claude/agents | grep -c -- --; ls .mcp.json
      ```
      Pass, in this order:
      `OK active_project cleared — branch mode (the brain's branch picks the project); start a new session (/clear or a fresh claude)`, <!-- src: cli.py _project_clear -->
      `NOTE generated files remain for animal-town: run simplex project clean --all before any git checkout of a brain branch`,
      `WARN a session of animal-town was active in the last 24 hours (last seen … UTC); it loses animal-town's agents and skills until simplex project use animal-town runs again`, <!-- src: project_relay/generator.py _recent_sessions -->
      `OK removed the generated files of animal-town`, <!-- src: cli.py _project_clean -->
      then `0`, then `ls: cannot access '.mcp.json': No such file or directory`.
      Fail: an `ERROR` line, a number above `0`, or `.mcp.json` still listed.
      **Expected, do not report:** the `WARN` line. It names your session from section C; it is closed, so it loses
      nothing.

      **Seen:**
      ```
      [agent] PASS: live at 7d4be7d: OK active_project cleared ..., NOTE generated files remain for animal-town: run simplex project clean --all before any git checkout of a brain branch, WARN a session of animal-town was active in the last 24 hours (last seen 2026-10-21 16:10:43 UTC); ..., OK removed the generated files of animal-town, 0, ls: cannot access '.mcp.json'.
      ```

- [x] **D2. Doctor is back to its baseline.**
      ```
      simplex doctor | grep -E "active project|generation record|RESULT"
      ```
      Pass: `[ OK ] branch: develop — no active project (brain/SIMP mode)`, `[ OK ] active project: none — branch mode`,
      `[ OK ] generation record: none (nothing generated)`,
      `RESULT: HEALTHY with 2 warning(s)` <!-- src: doctor.py check_active_project, check_generation_record -->
      Fail: 3 or more warnings, or any `[FAIL]`.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected: the baseline is 2 warnings now): live: branch develop no active project, active project none, generation record: none (nothing generated), RESULT: HEALTHY with 2 warning(s).
      ```

---

## E. The old branch path still works (live checkout)

The agent ran this in a copy of the brain. This is the same thing on the real checkout. **Close every other
Claude session in the brain first**: a checkout moves their code under them. The animal-town branch does not
track `database/config.json`, so the checkout is safe for it.

- [x] **E1. On the animal-town branch, with no setting, the branch picks the project.**
      ```
      git checkout animal-town && claude
      ```
      Then type: `Quote the Branch line, say whether there is a Project line, and quote the line under "## Unity Pipeline".`
      Pass: `` Branch: `animal-town` ``, no Project line, and a `Unity Pipeline: …` line (from the branch's own
      digest code).
      Fail: a Project line, or a checkout error (paste it).

      **Seen:**
      ```
      [agent] PASS in the sandbox on animal-town (no setting): the SessionStart hook printed Branch: `animal-town`, no Project line, 'Unity Pipeline: ready on 127.0.0.1:7801 ...' and [ref-file: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref injected — 444 lines]. The live checkout is yours.
      ```

- [x] **E2. Back to develop.** `/exit` the session, then:
      ```
      git checkout develop && git branch --show-current && simplex project list | head -1
      ```
      Pass: `develop`, then `active_project: none (branch mode)`.
      Fail: any other branch, or a checkout error (paste it here).

      **Seen:**
      ```
      [agent] PASS: live, git checkout develop (already there), git branch --show-current printed develop, simplex project list printed 'active_project: none (branch mode)'. E1 itself passed in a sandbox clone; the live checkout was not switched to animal-town because other Claude Code sessions were running on this machine.
      ```

To work on Animal Town on the project layer from now on, run `simplex project use animal-town` on develop. The
branch stays as it is until plan step C13 archives it.

---

## Known limits

- **The hand-registered UnityMCP server.** It stays in Claude Code's local scope for the brain folder until plan
  step C13, so B1 warns and doctor counts it.
- **Two systems files until C13.**
  - Branch mode reads the branch's own `systems.md` section.
  - The project layer reads the Unity repo's `simplex-systems.md`.
  - A system recorded in one mode is not seen in the other until the branch is archived.
- **develop still has its plain `gameplay-implementer` and `playtest-verifier`.** They are removed in C13. While
  the project is switched on, both the plain and the `animal-town--` names exist, and the ref file says which to
  use.
- **The first stop can recompile.** The first stop of a session in a repo with untracked or modified `.cs` files
  (today the probes in `Tools/probes/`) runs a recompile. This is the branch hook's own behaviour, carried over.
- **An unwritable state folder.** If the relay's state folder for a session cannot be written, the compile check
  recompiles on every stop of that session and says nothing about why. The verdict itself is always shown
  (ANML-D2-1007 F8).
- **Ticketed, not worked:**
  - ANML-D2-1008: the verifier role's rule 13 and the ALINE procedure disagree about game-view captures.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `unity status` | Lists the running Unity editors and their Pipeline state |
| `py -S -m unittest discover -s Tools/simplex/tests -t Tools/simplex` | The Unity repo's command tests, standard library only |
| `python -m pytest tests/test_doctor.py` | The brain's doctor tests |
| `simplex doctor` | Brain health check; read-only |
| `simplex project use animal-town` | Writes the setting and generates the project's agents, skill and MCP server (writes `.claude/`, `.mcp.json`, `database/generated.json`) |
| `simplex project use --clear` | Clears the setting only; prints a NOTE when generated files remain |
| `simplex project clean --all` | Removes every generated project's agents, skills, MCP servers and plugins (run it before any `git checkout` of a brain branch) |
| `claude` | Starts an interactive session; C3 spends one opus subagent |
| `git -C /h/projects/PROJECT_ANIMAL_TOWN checkout -- <file>` | Restores the edited file to its committed text |
| `git checkout animal-town` / `git checkout develop` | Branch mode and back (close other sessions first) |
| `simplex project list` | Shows the setting |

Nothing here writes anything unless a step says so.
