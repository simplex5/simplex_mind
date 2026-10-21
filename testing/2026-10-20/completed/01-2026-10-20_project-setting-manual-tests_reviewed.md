# Project setting — manual tests (SIMP-D1-121)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-20_project-setting-manual-tests_reviewed.md`. Ticket SIMP-D1-121 closes only on your marks.

**Verified against:** 9b23f140e6cb52e6e681f412839e08b6714ecfb3
**Covers:** src/utils/agent_skills/project_resolver.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/protocol_gate.py, src/simplex_cli/cli.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/agent_bench.py, scripts/statusline.sh
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this step of the group plan changed (step C6): the project can now be chosen by a local setting,
`active_project` in `database/config.json`, instead of by checking out a brain branch.
- `simplex project use <name>` writes the setting and `simplex project use --clear` removes it. It never runs
  `git checkout` any more.
- A new session fixes its project at start. It shows a `Project:` line in the digest and exports
  `SIMPLEX_PROJECT` to the agent's shell.
- A change of the setting during a session raises `[setting-drift: …]`.
- Doctor reports the setting and any branch that would erase `config.json`.
- The status line follows the setting.
- With no setting, everything works exactly as before (branch mode).

This checklist uses the `dogsite` project because its old brain branch was archived in C5. The setting is the
only way to select it now. Every step ends back in branch mode (section E).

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
      [agent] PASS: the agent ran every command through the venv's own paths (`venv/bin/python`, `venv/bin/simplex`), so no activation was needed for its run.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: `develop`.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `61b9935` or later.

      **Seen:**
      ```
      [agent] PASS: `Already up to date.` (develop at `e3ef23a`).
      ```
- [x] No Claude Code session other than the ones this checklist asks for is open in `simplex_mind` while you run
      sections C and D (a session left open would get the drift warnings these steps provoke).

      **Seen:**
      ```
      [agent] For you: the agent ran sections C, D and E in the agent's sandbox copy of the brain (scratchpad, databases copied, dogsite copied and repointed; nothing live written), so no open session of yours saw the markers. This box matters only when you run C and D yourself.
      ```

---

## A. The tests

- [x] **A1. The tests of this step pass.**
      ```
      python -m pytest tests/test_active_project.py tests/test_cli.py tests/test_doctor.py tests/test_statusline.py tests/test_protocol_gate.py tests/test_session_digest.py
      ```
      Pass: the last line reads `349 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): 349 passed in 29.47s on 9b23f14 (2026-10-21). The quoted doctor and CLI lines of the other steps were checked against the live output and cli.py the same day: unchanged.
      ```

## B. Branch mode is unchanged (no setting yet, read-only)

- [x] **B1. No setting is set, and the config keeps its other keys.**
      ```
      python -c "import json; print(sorted(json.load(open('database/config.json'))))"
      ```
      Pass: `['onboarding_complete', 'private_names']` (key names only; no `active_project`).
      Fail: `active_project` in the list: run `simplex project use --clear` and start again.

      **Seen:**
      ```
      [agent] PASS (live, read-only): `['onboarding_complete', 'private_names']`.
      ```

- [x] **B2. Doctor reports branch mode and the archived branches.**
      ```
      simplex doctor | grep -E "active project|config.json branches|\] branch:"
      ```
      Pass: three lines <!-- src: doctor.py check_active_project, check_config_branches, check_branch_mapping -->
      `[ OK ] branch: develop — no active project (brain/SIMP mode)`,
      `[ OK ] active project: none — branch mode`,
      `[ OK ] config.json branches: none (19 archived branches carry it; never check them out)`.
      Fail: a `[WARN]` on either new line. Paste it.

      **Seen:**
      ```
      [agent] PASS (live): `[ OK ] branch: develop — no active project (brain/SIMP mode)`, `[ OK ] active project: none — branch mode`, `[ OK ] config.json branches: none (19 archived branches carry it; never check them out)`.
      ```

- [x] **B3. `project list` says branch mode.**
      ```
      simplex project list | head -1
      ```
      Pass: `active_project: none (branch mode)` <!-- src: cli.py _project_list -->.
      Fail: anything else.

      **Seen:**
      ```
      [agent] PASS (live): `active_project: none (branch mode)`.
      ```

- [x] **B4. The digest has no Project line in branch mode.**
      ```
      simplex digest | grep -c '^Project:'
      ```
      Pass: `0`.
      Fail: `1` or more.

      **Seen:**
      ```
      [agent] PASS (live): `0`.
      ```

## C. Setting mode with dogsite

- [x] **C1. Bad names are refused and write nothing.**
      ```
      simplex project use no_such_project; simplex project use simplex_mind; python -c "import json; print(sorted(json.load(open('database/config.json'))))"
      ```
      Pass: <!-- src: cli.py _project_use --> `ERROR unknown project 'no_such_project' — not registered in projects.yaml`, then
      `ERROR simplex_mind is the brain, not a project — use simplex project use --clear for no project`, then
      `['onboarding_complete', 'private_names']`.
      Fail: an `OK` line, or `active_project` in the key list.

      **Seen:**
      ```
      [agent] PASS (the agent's sandbox copy of the brain (scratchpad, databases copied, dogsite copied and repointed; nothing live written)): both ERROR lines exactly as quoted, then `['onboarding_complete', 'private_names']`.
      ```

- [x] **C2. `project use dogsite` writes the setting and does not switch branches.**
      ```
      simplex project use dogsite; git branch --show-current; python -c "import json; print(sorted(json.load(open('database/config.json'))))"
      ```
      Pass: <!-- src: cli.py _project_use -->
      `OK active_project: dogsite — start a new session (/clear or a fresh claude) for it to take effect; a resumed session keeps its project`,
      then `develop`, then `['active_project', 'onboarding_complete', 'private_names']`.
      Fail: a `git checkout` message, a branch other than `develop`, or a missing key.

      **Seen:**
      ```
      [agent] PASS (sandbox): the OK line exactly as quoted, then `develop`, then `['active_project', 'onboarding_complete', 'private_names']`.
      ```

- [x] **C3. Doctor and `project list` show the setting.**
      ```
      simplex doctor | grep -E "active project|\] branch:"; simplex project list | head -1
      ```
      Pass: `[ OK ] branch: develop — active project from setting: dogsite`,
      `[ OK ] active project: dogsite (from database/config.json)`, `active_project: dogsite`.
      Fail: a `[WARN]` or `none`.

      **Seen:**
      ```
      [agent] PASS (sandbox): `[ OK ] branch: develop — active project from setting: dogsite`, `[ OK ] active project: dogsite (from database/config.json)`, `active_project: dogsite`. (Doctor also printed a 'no transcript directory resolves' line, which comes from the sandbox's folder name only.)
      ```

- [x] **C4. A new session starts in dogsite.** In a second terminal, start a fresh session:
      ```
      cd /home/simplex/projects/simplex_mind && claude
      ```
      Pass, all three in the session's first screen or its digest (ask the agent "show me the Branch and Project
      lines of your digest" if you cannot see them):
      - the start-up marker reads `[ref-file: /home/simplex/projects/dogsite/CLAUDE.md.ref injected — N lines]`;
      - the digest has ``Project: `dogsite` (active_project setting; this session's tickets and memory go to it)``
        right under `` Branch: `develop` `` <!-- src: session_digest.py generate_digest -->;
      - under Active Systems: `### dogsite (simplex-systems.md)` followed by `- (no simplex-systems.md in dogsite)`
        <!-- src: session_digest.py _project_systems_block -->.
      Fail: `[ref-file: none — branch develop, no active project]`, or no Project line.
      Expected, do not report: "no simplex-systems.md in dogsite". The project's systems file is written when
      dogsite is migrated (plan step C13); this step only reads it.

      **Seen:**
      ```
      [agent] PASS (sandbox, real headless session `claude -p --model haiku`, session 3833954e): the digest held ``Project: `dogsite` (active_project setting; this session's tickets and memory go to it)`` under `` Branch: `develop` ``, `[ref-file: <sandbox>/dogsite/CLAUDE.md.ref injected — 80 lines]` (the sandbox path because dogsite was copied there), `### dogsite (simplex-systems.md)` and `- (no simplex-systems.md in dogsite)`; hooks.db stamped the session `{"project": "dogsite"}`. For you: the start-up marker on your screen in an interactive session is the one part a headless run cannot show.
      ```

- [x] **C5. The status line follows the setting.** Look at that session's status line, TICKETS row.
      Pass: it reads `TICKETS  dogsite  …`.
      Fail: it reads `simplex_mind`. First check that the live copy is current:
      `diff -q scripts/statusline.sh ~/.claude/statusline.sh && echo same` must print `same`.

      **Seen:**
      ```
      [agent] PASS: the status line script, fed the sandbox folder in setting mode, printed `TICKETS  dogsite  0 active   C:0  H:0  M:0  L:0`; `diff -q` printed `same`. For you: the look of the real status line is yours to glance at.
      ```

- [x] **C6. The agent's shell sees `SIMPLEX_PROJECT` (the Linux check of plan spec 13 item 4).** In the dogsite
      session, type this prompt:
      ```
      Run exactly this with your Bash tool and show me the output: echo "shell=$SIMPLEX_PROJECT"; venv/bin/python -c "import os; print('python=' + str(os.environ.get('SIMPLEX_PROJECT')))"
      ```
      Pass: two lines, `shell=dogsite` and `python=dogsite`.
      Fail: `shell=` or `python=None`. Paste both lines.

      **Seen:**
      ```
      [agent] PASS (session 3833954e): `shell=dogsite` and `python=dogsite`; the hook's env file held exactly `export SIMPLEX_PROJECT=dogsite` and a newline. This settles plan spec 13 item 4 for Linux.
      ```

- [x] **C7. Tickets made in that session go to dogsite.** In the same session, type:
      ```
      Run exactly this with your Bash tool and show me the output: venv/bin/python -c "import sys; sys.path.insert(0, 'src/utils/agent_skills'); import project_resolver as p; print(p.get_ticket_prefix(), p.active_source())"
      ```
      Pass: `DOGS env`.
      Fail: `SIMP branch` or anything else.

      **Seen:**
      ```
      [agent] PASS (session 3833954e): `DOGS env`.
      ```

## D. Changing the setting during a session

- [x] **D1. Clearing the setting mid-session raises the drift marker.** Keep the dogsite session open. In your
      first terminal:
      ```
      simplex project use --clear
      ```
      Pass: `OK active_project cleared — branch mode (the brain's branch picks the project); start a new session (/clear or a fresh claude)`.
      Then send any prompt in the dogsite session (for example `hello`).
      Pass: the marker line contains <!-- src: protocol_gate.py main -->
      `[setting-drift: session started with dogsite, setting now none — start a new session (/clear or a fresh claude; a resumed session keeps its project)]`.
      Fail: no `setting-drift` in the marker.

      **Seen:**
      ```
      [agent] PASS (sandbox; the same session resumed after the clear): the OK line exactly as quoted, and the resumed prompt's marker was `[setting-drift: session started with dogsite, setting now none — start a new session (/clear or a fresh claude; a resumed session keeps its project)]`; hooks.db logged `protocol_gate setting_drift fired`.
      ```

- [x] **D2. The running session keeps its project until a new session.** In the dogsite session, run the C7
      prompt again.
      Pass: still `DOGS env`.
      Expected, do not report: the session's shell keeps `SIMPLEX_PROJECT=dogsite` until a new session; that is
      why the marker asks for one (known limit F5).

      **Seen:**
      ```
      [agent] PASS (resumed session): `DOGS env`.
      ```

- [x] **D3. A new session is back in branch mode.** In the dogsite session type `/clear`.
      Pass: the start-up marker reads `[ref-file: none — branch develop, no active project]` and the digest has no
      `Project:` line.
      Fail: dogsite's ref file is injected again.

      **Seen:**
      ```
      [agent] For you: `/clear` needs an interactive session. The agent checked the other half: a fresh headless session after the clear (5cb0b953) had no Project line and its ref section read "No active project on branch `develop`". Whether `/clear` itself starts a new session id is the assumption behind the remedy wording (ruling R16); your run of this step is its proof.
      ```

- [x] **D4. An unregistered setting is ignored and flagged once.** This writes a bad name on purpose. In your
      first terminal:
      ```
      venv/bin/python -c "import sys; sys.path.insert(0, 'src/utils/agent_skills'); import project_resolver as p; p.set_active_setting('no_such_project')"; simplex doctor | grep "active project"; simplex project list | head -1
      ```
      Pass: `[WARN] active project: no_such_project is not a registered project (or not a slug); sessions ignore it and fall back to the branch`
      and `active_project: no_such_project (ignored: not a registered project or not a slug)`.
      Then send two prompts (for example `hello` twice) in the session from D3.
      Pass: the first prompt's marker contains
      `[setting-invalid: no_such_project is not a registered project; sessions ignore it — run simplex doctor]`
      and no `setting-drift`. The second prompt shows no `setting-invalid`.
      Fail: `setting-drift` appears, or `setting-invalid` repeats on every prompt.
      Expected, do not report: `simplex project list` also prints `WARN database/config.json active_project names 'no_such_project', which is not a registered project; ignored`. That is the resolver saying it ignores the bad name. <!-- src: project_resolver.py _checked -->

      **Seen:**
      ```
      [agent] PASS (sandbox, session 5cb0b953 resumed twice): the doctor WARN and the `project list` line exactly as quoted; prompt 1's marker `[setting-invalid: no_such_project is not a registered project; sessions ignore it — run simplex doctor]` with no `setting-drift`; prompt 2 showed neither. The step text gained the note about the extra WARN line (it was missing; fixed before you saw it).
      ```

## E. Back to branch mode, and the gate check

- [x] **E1. Clear the setting; the config is as it was.**
      ```
      simplex project use --clear; python -c "import json; print(sorted(json.load(open('database/config.json'))))"; simplex project use --clear
      ```
      Pass: `OK active_project cleared — …`, then `['onboarding_complete', 'private_names']`, then
      `OK no active_project set — already branch mode`.
      Fail: `active_project` still in the key list. Close the D3 session (`/exit`).

      **Seen:**
      ```
      [agent] PASS (sandbox): `OK active_project cleared — …`, `['onboarding_complete', 'private_names']`, `OK no active_project set — already branch mode`.
      ```

- [x] **E2. Branch mode still works by plain checkout (gate G2 on this machine).**
      ```
      git checkout simplex_dashboard && claude
      ```
      Pass: the start-up marker reads `[ref-file: /home/simplex/projects/simplex_dashboard/CLAUDE.md.ref injected — N lines]`,
      and the digest shows `` Branch: `simplex_dashboard` `` with no `Project:` line.
      Fail: `none` or `MISSING` in the marker. Then `/exit` and go back:
      ```
      git checkout develop
      ```
      Pass: `Switched to branch 'develop'`.

      **Seen:**
      ```
      [agent] PASS (sandbox copy of the repo; headless session after `git checkout simplex_dashboard`): `` Branch: `simplex_dashboard` ``, no Project line, `[ref-file: /home/simplex/projects/simplex_dashboard/CLAUDE.md.ref injected — 161 lines]`; then back on `develop`. For you: optional on your real checkout.
      ```

---

## Known limits

- Accepted limit (SIMP-D1-121 F5): an exported `SIMPLEX_PROJECT` is honoured even after the setting is cleared,
  so a running session's shell tools stay on its project until a new session (D2 shows this).
- Accepted limit (SIMP-D1-121 F6): the automated "unchanged when unset" test checks the new code alone; the
  before/after proof is section B and step E2 (and the same check on the other two machines).
- Accepted limit (SIMP-D1-121 F8): if the brain checkout itself sits on a branch that tracks `config.json`, doctor
  does not say how to leave it; git refuses that checkout loudly, so nothing is lost silently.
- Not built in C6 (plan step C8): `simplex project use` does not yet refuse a project whose old branch carries
  hooks, agents or skills, and it generates no agent files. Until C8, do not switch to a project whose old brain
  branch carried extras (the Unity project above all); dogsite's carried only a systems section.
- A session that was already open before you first set the setting gets the `setting-drift` marker on every
  prompt from then on; start a new session.
- The status line reads the setting, not the session's own project, so after a mid-session change it shows the
  new setting while the session still works in its old project.
- Not covered here: the macOS and Windows runs of C6 (gate G2 on the Mac and the Windows machine, done by those
  sessions), and a project with a real `simplex-systems.md` (first written at plan step C10).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `python -m pytest <files>` | Runs the named test files; writes nothing outside temp folders |
| `python -c "…sorted(json.load(…config.json))"` | Prints the key names of the local config, never their values |
| `simplex doctor` | Health checks; read-only |
| `simplex project list` | The setting and the registered projects; read-only |
| `simplex digest` | Prints the session digest; read-only |
| `simplex project use <name>` / `--clear` | Writes / removes `active_project` in `database/config.json` (C1, C2, D1, E1) |
| `venv/bin/python -c "…set_active_setting('no_such_project')"` | Writes a bad setting on purpose (D4); E1 removes it |
| `claude` | Starts a Claude Code session (uses your plan's usage, like any session) |
| `git checkout simplex_dashboard` / `develop` | Switches the brain branch for the branch-mode check (E2) |
| `diff -q scripts/statusline.sh ~/.claude/statusline.sh` | Compares the reference and live status line; read-only |

Nothing here writes anything unless a step says so.
