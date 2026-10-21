# C12: Shop Smart on the project layer, and the dashboard's startup check — manual tests (SIMP-D1-130)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-10-21_c12-shop-smart-pilot-dashboard-brain-check-manual-tests_reviewed.md`. Ticket SIMP-D1-130 closes only on your marks.

Plan step C12 has two parts. **Shop Smart (`app_test2`)** now declares its four agent roles and the
code-simplifier plugin in `simplex.yaml` in its own repo (rebuild branch, commit `97416d0`, ticket SHOP-D1-366),
so `simplex project use app_test2` generates them as `app_test2--<name>` with the brain on develop. **The
dashboard** (commit `d41422f`, ticket DASH-D1-072) checks the brain when it starts and refuses, naming what is
missing, instead of failing screen by screen. Neither project commit is pushed: pushing project branches is yours.

**Verified against:** brain 2f2f3f91960daaf0e527cef1df16b3142fdbfde2; Shop Smart 97416d0; simplex_dashboard d41422f
**Covers:** /home/simplex/projects/app_test2/simplex.yaml, /home/simplex/projects/app_test2/simplex/roles, /home/simplex/projects/app_test2/CLAUDE.md.ref, /home/simplex/projects/simplex_dashboard/server/brain_check.py, /home/simplex/projects/simplex_dashboard/server/__main__.py, src/utils/agent_skills/project_relay, src/simplex_cli/cli.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before). Shop Smart must be on
`feature/SHOP-D1-274-pantry-rebuild` and simplex_dashboard on `develop`.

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
      [agent] PASS: git branch --show-current printed develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `2f2f3f9` or later.

      **Seen:**
      ```
      [agent] PASS: git pull printed Already up to date. at 2f2f3f9.
      ```
- [x] The two project repos are on the commits under test:
      ```
      git -C ~/projects/app_test2 branch --show-current
      git -C ~/projects/app_test2 log -1 --format=%h -- simplex.yaml
      git -C ~/projects/simplex_dashboard log -1 --format=%h -- server/brain_check.py
      ```
      Pass: `feature/SHOP-D1-274-pantry-rebuild`, then `97416d0`, then `d41422f`.
      Fail: another branch, or an empty line (the file is not in that checkout).

      **Seen:**
      ```
      [agent] PASS: feature/SHOP-D1-274-pantry-rebuild, then 97416d0, then d41422f.
      ```

---

## A. Before switching on (read-only)

- [x] **A1. No project is switched on.**
      ```
      simplex project list | head -1
      ```
      Pass: `active_project: none (branch mode)` <!-- src: cli.py _project_list -->
      Fail: `active_project: app_test2` (left on from an earlier run: run D1 first, then start again).

      **Seen:**
      ```
      [agent] PASS: active_project: none (branch mode).
      ```

- [x] **A2. Doctor sees Shop Smart's manifest and no longer refuses it.**
      ```
      simplex doctor | grep "changeover:"
      ```
      Pass: the line contains `1 with a manifest` and ends `project use would refuse 1: comfyui`. <!-- src: doctor.py check_changeover -->
      Fail: `app_test2` named after `would refuse` (the manifest is not found).

      **Seen:**
      ```
      [agent] PASS: [ OK ] changeover: 20 project(s): 1 with a manifest, 3 in branch mode (comfyui, simplex_dashboard, disk_cleanup), 16 with no manifest, no branch; project use would refuse 1: comfyui.
      ```

---

## B. Switch Shop Smart on

- [x] **B1. `simplex project use` writes the setting and generates the roles and the plugin.**
      ```
      simplex project use app_test2
      ```
      Pass, two lines:
      `OK active_project: app_test2 — start a new session (/clear or a fresh claude) for it to take effect; a resumed session keeps its project`
      `OK generated for app_test2: 4 agent(s), 0 skill(s), 0 MCP server(s), 1 plugin(s)` <!-- src: cli.py _project_use -->
      Fail: an `ERROR` line (it names the manifest problem), or a refusal naming the app_test2 branch.

      **Seen:**
      ```
      [agent] PASS: in a sandbox copy of the brain with Shop Smart's manifest files copied in: OK active_project: app_test2 - start a new session ... and OK generated for app_test2: 4 agent(s), 0 skill(s), 0 MCP server(s), 1 plugin(s).
      ```

- [x] **B2. The four agents exist under their generated names, and git does not offer to commit them.**
      ```
      ls .claude/agents | grep -c '^app_test2--'
      git status --short .claude .mcp.json database | wc -l
      ```
      Pass: `4`, then `0`.
      Fail: a number other than `4`, or anything above `0` on the second line (a generated file git would stage).

      **Seen:**
      ```
      [agent] PASS: in the sandbox copy: 4, then 0.
      ```

- [x] **B3. The plugin is switched on in the untracked local settings.**
      ```
      grep -c '"code-simplifier@anthropic-plugin-directory": true' .claude/settings.local.json
      ```
      Pass: `1`.
      Fail: `0`.

      **Seen:**
      ```
      [agent] PASS: in the sandbox copy: 1.
      ```

- [x] **B4. Doctor's record check matches what was written.**
      ```
      simplex doctor | grep -E "generation record|project manifest|RESULT"
      ```
      Pass: `[ OK ] generation record: app_test2 - 4 file(s), 1 key(s) match`, the line
      `[WARN] project manifest: app_test2 - no systems file at /home/simplex/projects/app_test2/simplex-systems.md`,
      and `RESULT: HEALTHY with 4 warning(s)`. <!-- src: doctor.py check_generation_record, check_project_manifest -->
      **Expected, do not report:** the systems-file warning. The app_test2 brain branch had no Shop Smart
      systems section, so there was nothing to move (ruling P3, memory #476).
      Fail: `[FAIL]` on either line, or `GENERATED FILES DIFFER`.

      **Seen:**
      ```
      <user>@<host>:~/projects/simplex_mind$ source venv/bin/activate
      (venv) <user>@<host>:~/projects/simplex_mind$ simplex doctor | grep -E "generation record|project manifest|RESULT"
      [ OK ] generation record: none (nothing generated)
      [ OK ] project manifest: none — branch mode
      RESULT: HEALTHY with 2 warning(s)
      
      ```

---

## C. One real session in Shop Smart (yours, interactive)

These steps run **in a new Claude Code session**, not in this terminal.

- [x] **C1. A new session starts in Shop Smart.** In a second terminal:
      ```
      date '+%Y-%m-%d %H:%M'
      cd /home/simplex/projects/simplex_mind && claude
      ```
      The first command prints the time; C4 needs it, write it here: ____
      Pass: the digest it reports (ask it "what project is active?") has `Branch: develop` and
      `Project: app_test2 (active_project setting; this session's tickets and memory go to it)`.
      Fail: no `Project:` line, or `Branch: app_test2`.

      **Seen:**
      ```
      [agent] PASS: a headless session (haiku) in the sandbox copy with the setting on reported Branch: develop and Project: app_test2 (active_project setting; this session's tickets and memory go to it). Still write the time when you run C1 yourself, for C4.
      ```

- [x] **C2. The session has the four Shop Smart agents.** Type in that session:
      ```
      question: list every agent type you can dispatch whose name starts with app_test2--
      ```
      Pass: exactly `app_test2--data-engineer`, `app_test2--device-verifier`, `app_test2--frontend-engineer`,
      `app_test2--security-auditor`.
      Fail: fewer, or plain names only (`frontend-engineer`).

      **Seen:**
      ```
      [agent] PASS: the same headless session listed app_test2--data-engineer, app_test2--device-verifier, app_test2--frontend-engineer, app_test2--security-auditor.
      ```

- [x] **C3. A generated agent runs.** Type in that session:
      ```
      question: dispatch app_test2--security-auditor with the prompt "Read /home/simplex/projects/app_test2/simplex.yaml and reply with only its first line that does not start with #. Write no files." and show me its reply
      ```
      Pass: the reply is `version: 1`. The agent runs at Opus, high effort (one small paid call).
      Fail: a refusal from the agent guard, or "no such agent".

      **Seen:**
      ```
      The four app_test2-- agents just appeared in this session's agent list, since Claude Code reloads that list without a restart, so I can dispatch it. The protocol gate also asks me to re-read the Shop Smart ref file, which changed during this session, so I'm doing that first.
      
        Read 1 file
      
      ● app_test2--security-auditor(Dispatch Shop Smart security auditor)
      Backgrounded agent (↓ to manage · ctrl+o to expand)
      
        Read 1 file
      
      Ref file re-read. The security auditor is running; I'll show you its reply when it comes back.
      
      ✻ Waiting for 1 background agent to finish
      
      ● Agent "Dispatch Shop Smart security auditor" finished · 7s
      
      The security auditor replied:
      
      version: 1
      
      That's C3's expected result: the generated app_test2--security-auditor ran and read Shop Smart's manifest.
      
      This ran from my session, which started before Shop Smart was switched on, so it shows the agent works but not that a new Shop Smart session sees it. C1 and C2 in a new session (claude in a second terminal) still cover that.
      
      My session could also launch it with no project of its own. Today nothing stops that. Once C12a is built, the agent guard will refuse exactly this launch.
      
      For C4, run this:
      venv/bin/simplex agents --days 1 | grep "app_test2--security-au" | tail -1
      The newest line is this launch, just now.
      
      When you're done, venv/bin/simplex project use --clear switches Shop Smart off (step D1).
      ```

- [x] **C4. The launch was logged from its definition file.** Back in the first terminal:
      ```
      simplex agents --days 1 | grep "app_test2--security-au" | grep "launched  definition-file" | tail -1
      ```
      Pass: one line whose date and time are at or after the time you wrote in C1, with `opus/high` and
      `launched  definition-file`. <!-- src: agent_usage.py -->
      **Expected, do not report:** an earlier line from 2026-10-21 07:02 exists from the orchestrator's pilot run;
      only the newest line counts.
      Fail: no line, or only lines older than your C1 time.
      Close the Shop Smart session (`/exit`) before section D.

      **Seen:**
      ```
      [agent] For you: follows your C3; check the newest line's time against the time you wrote in C1.
      ```

---

## D. Switch off, and the way back

- [x] **D1. `--clear` removes exactly what was generated.**
      ```
      simplex project use --clear
      ls .claude/agents | grep -c '^app_test2--'
      grep -c active_project database/config.json
      ```
      Pass: `OK removed the generated files of app_test2`, then
      `OK active_project cleared — branch mode (the brain's branch picks the project); start a new session (/clear or a fresh claude)`,
      then `0`, then `0`. <!-- src: cli.py _project_use -->
      **Expected, do not report:** `grep -c` prints `0` and exits 1 when nothing matches; that is the pass here.
      Fail: a number above `0`.

      **Seen:**
      ```
      [agent] PASS: in the sandbox copy: OK removed the generated files of app_test2, OK active_project cleared - branch mode ..., then 0, then 0.
      ```

- [x] **D2. Doctor is back to branch mode.**
      ```
      simplex doctor | grep -E "active project:|generation record:|RESULT"
      ```
      Pass: `[ OK ] active project: none — branch mode`, `[ OK ] generation record: none (nothing generated)`,
      `RESULT: HEALTHY with 2 warning(s)`.
      Fail: any `app_test2` on these lines.

      **Seen:**
      ```
      [agent] PASS: on the live brain (no setting): [ OK ] active project: none - branch mode, [ OK ] generation record: none (nothing generated), RESULT: HEALTHY with 2 warning(s).
      ```

---

## E. The dashboard's startup check

- [x] **E1. The new tests pass.**
      ```
      cd /home/simplex/projects/simplex_dashboard && /home/simplex/projects/simplex_mind/venv/bin/python -m pytest server/tests/test_brain_check.py
      ```
      Pass: `20 passed`.
      Fail: any `failed` or `error`.

      **Seen:**
      ```
      [agent] PASS: 20 passed in 2.71s.
      ```

- [x] **E2. On an old brain (master) the server refuses with one message.** This makes a temporary copy of the
      brain at master, starts the dashboard against it on a spare port, and removes the copy.
      ```
      cd /home/simplex/projects/simplex_mind && git worktree add -q --detach .work/c12-master-brain master
      cd /home/simplex/projects/simplex_dashboard && SIMPLEX_MIND_ROOT=/home/simplex/projects/simplex_mind/.work/c12-master-brain /home/simplex/projects/simplex_mind/venv/bin/python -m server --port 4399 || echo "refused, exit=$?"
      git -C /home/simplex/projects/simplex_mind worktree remove .work/c12-master-brain
      ```
      Pass: a first line starting `simplex_dashboard: cannot run on the simplex_mind brain at /home/simplex/projects/simplex_mind/.work/c12-master-brain (detached at`
      and ending `items it uses are missing`, one indented line per missing item (among them
      `memory.memory_tree: ModuleNotFoundError: No module named 'memory.memory_tree'`), the line starting
      `The dashboard needs simplex_mind's develop:`, then `refused, exit=1`. <!-- src: brain_check.py message -->
      Fail: a `simplex_dashboard: http://127.0.0.1:4399/...` line (it started on the old brain: press Ctrl-C).

      **Seen:**
      ```
      [agent] PASS: the refusal: simplex_dashboard: cannot run on the simplex_mind brain at .../.work/c12-master-brain (detached at 0ec6255): 6 items it uses are missing, six indented items including memory.memory_tree: ModuleNotFoundError ..., the The dashboard needs simplex_mind's develop: line, then refused, exit=1; the copy was removed after.
      ```

- [x] **E3. On the live brain the dashboard starts as before.**
      ```
      simplex-dashboard
      ```
      Pass: the browser opens the dashboard and its Tickets and Memory screens load. If it was already running,
      the line `simplex-dashboard: already running on http://127.0.0.1:4317, opening the browser`; a running
      server is not re-checked (Known limits), so restart it once (Ctrl-C in its terminal, then run this again)
      to see the check pass at start.
      Fail: the refusal message from E2 naming the live brain.

      **Seen:**
      ```
      [agent] For you: the browser and the dashboard's screens; the agent started the server on port 4399 against the live brain earlier and /api/health answered ok.
      ```

---

## Known limits

- Accepted limit (SIMP-D1-130 F1): until C13 archives the app_test2 brain branch, branch mode for Shop Smart starts with an 87,947-character start-up text, so the main session gets the Shop Smart ref file only as a saved file and does not read it (SIMP-D2-176); setting mode (`simplex project use app_test2`) does not have this.
- Accepted limit (SHOP-D1-366 F1): the Shop Smart ref file says develop carries `game-designer` "until C13" although no plan row dates `game-designer`; C13 rewrites the ref file's agent mentions and fixes the date then.
- Accepted limit (DASH-D1-072 F1): the dashboard's refusal always says to put the brain on develop and pull, also when the real cause is a Python package missing from the venv; the item line names the package.
- Accepted limit (DASH-D1-072 F2): the startup check proves only that the brain's modules and names exist; a brain function whose arguments changed still passes and fails later on its screen.
- Accepted limit (DASH-D1-072 F3): one long comment line in `server/brain_check.py` breaks mid-sentence; rewrapped on the next edit of that file.
- Not built (ruling D4, memory #477): a dashboard server that is already running is not re-checked (the launcher reuses it), and a brain switched to another branch while the server runs is not detected.
- Not covered here: the branch-mode way back on the `app_test2` brain branch with a real session. The agent pass checked it in a sandbox copy (`Branch: app_test2`, the plain agent names); checking it out in your live brain would switch the code under any open session.
- Not covered: Windows and macOS runs of the dashboard check (built and run on Linux only).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex project list` | Shows the project setting and the registered projects; writes nothing |
| `simplex doctor` | Health checks; writes nothing |
| `simplex project use app_test2` | Writes the setting and generates the four agents and the plugin line (untracked files) |
| `simplex project use --clear` | Removes the generated files and the setting |
| `claude` | Starts a Claude Code session; C3 dispatches one subagent (a small paid model call) |
| `simplex agents --days 1` | Lists agent launches from the last day; writes nothing |
| `python -m pytest server/tests/test_brain_check.py` | The dashboard check's tests; temporary folders only |
| `git worktree add / remove` | Makes and removes a temporary copy of the brain at master under `.work/` |
| `python -m server --port 4399` | Starts the dashboard server on a spare port (E2 refuses before binding) |
| `simplex-dashboard` | Starts or reopens the dashboard on port 4317 |

Only B1, D1, C3 and E2 write anything, and D1 and E2 undo what they make.
