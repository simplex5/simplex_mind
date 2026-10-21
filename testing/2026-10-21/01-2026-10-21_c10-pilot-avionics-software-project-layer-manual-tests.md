# C10 pilot: avionics-software on the project layer — manual tests (SIMP-L3-066)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-21_c10-pilot-avionics-software-project-layer-manual-tests_reviewed.md`. Ticket SIMP-L3-066 closes only on your marks.

Plan step C10 switches the first project from its brain branch to the project layer. avionics-software has no
extras (no hooks, agents, skills or MCP servers), so it has **no manifest**. Its systems section now lives in
`~/projects/avionics-software/simplex-systems.md`, which the company repo ignores (`.git/info/exclude`, like
`CLAUDE.md.ref`). Nothing in the brain's code changed in this step. These steps switch the project on, run one
session in it, switch it off, and go back to the old branch path.

**Verified against:** 2d62c32
**Covers:** src/simplex_cli/cli.py, src/utils/agent_skills/project_relay/generator.py, src/utils/agent_skills/project_relay/generated.py, src/utils/agent_skills/project_relay/changeover.py, src/utils/agent_skills/project_relay/manifest.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/project_resolver.py, src/utils/agent_skills/doctor.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/Users/blackstar/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /Users/blackstar/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `2d62c32` or later.

---

## A. Before switching on (read-only)

- [ ] **A1. No project is switched on yet.**
      ```
      simplex project list | head -1
      ```
      Pass: `active_project: none (branch mode)` <!-- src: cli.py _project_list -->
      Fail: `active_project: avionics-software` (left on from an earlier run: run D1 first, then start again).

- [ ] **A2. The systems file exists and the company repo does not see it.**
      ```
      cat ~/projects/avionics-software/simplex-systems.md | grep -c "### avionics-software (prefix AVS)"
      git -C ~/projects/avionics-software check-ignore simplex-systems.md CLAUDE.md.ref
      git -C ~/projects/avionics-software status --short | wc -l | tr -d ' '
      ```
      Pass: `1`, then the two file names `simplex-systems.md` and `CLAUDE.md.ref`, then `0`.
      Fail: `0` on the first line (file missing), a name missing from the second (git would offer to commit it
      to the company repo), or a number above `0` on the third.

---

## B. Switch the project on

- [ ] **B1. `simplex project use` writes the setting and generates nothing.**
      ```
      simplex project use avionics-software
      ```
      Pass, two lines:
      `OK active_project: avionics-software — start a new session (/clear or a fresh claude) for it to take effect; a resumed session keeps its project`
      `OK avionics-software has no manifest (simplex.yaml): nothing to generate` <!-- src: cli.py _project_use -->
      Fail: an `ERROR` line (for example a changeover refusal naming what the branch carries).

- [ ] **B2. Doctor sees the setting and the systems file.**
      ```
      simplex doctor | grep -E "active project|project manifest|generation record|RESULT"
      ```
      Pass:
      `[ OK ] branch: develop — active project from setting: avionics-software`
      `[ OK ] active project: avionics-software (from database/config.json)`
      `[ OK ] generation record: none (avionics-software has no manifest: nothing to generate)`
      `[ OK ] project manifest: avionics-software: no manifest; systems file /Users/blackstar/projects/avionics-software/simplex-systems.md`
      `RESULT: HEALTHY with 3 warning(s)` <!-- src: doctor.py check_active_project, check_generation_record, check_project_manifest -->
      Fail: a `[FAIL]` line or `DEGRADED`.
      **Expected, do not report:** the third warning is `machine-level content: 8 item(s) outside any manifest:
      skills cubesat-cad, …; MCP servers autodesk-fusion, freecad`. Doctor warns about this Mac's machine-level
      skills and MCP servers only while a project is switched on; step C13 moves them into the cubesat and cad
      manifests. The other two warnings are the usual ones (subconscious audit, Claude Code version).

---

## C. One real session in the project (you, interactive)

- [ ] **C1. A fresh session starts in avionics-software.** In a second terminal:
      ```
      cd /Users/blackstar/projects/simplex_mind && claude
      ```
      Then type: `Quote the Branch and Project lines of your session digest, and the lines under the heading "### avionics-software (simplex-systems.md)".`
      Pass: the agent quotes `` Branch: `develop` ``,
      `` Project: `avionics-software` (active_project setting; this session's tickets and memory go to it) `` <!-- src: session_digest.py _render -->
      and one line starting `- **avionics-software (prefix AVS)**: BX-02 Avionics Software (SIL) prototype`.
      Fail: no Project line, or `(no simplex-systems.md in avionics-software)` under the heading.
      **Expected, do not report:** before answering, the agent reads `CLAUDE.md.ref` because the digest says it
      is too large to inject (`[ref-file: … — 67 lines, not injected: too large …]`). The branch path does the
      same today (SIMP-D2-176's designed path).

- [ ] **C2. Its tickets are the project's.** In the same session type: `list the open tickets`.
      Pass: the tickets listed are `AVS-L3-…` (for example `AVS-L3-002`), none `SIMP-…`.
      Fail: SIMP tickets (the session is still on the brain's database).

- [ ] **C3. The session behaves normally otherwise.** Ask it anything you would usually ask about this
      project, then type `/exit`.
      Pass: in your judgement, nothing is missing or odd compared with a session on the avionics-software branch.
      Fail: write what looked wrong under this box.

---

## D. Switch the project off

- [ ] **D1. `--clear` removes the setting.**
      ```
      simplex project use --clear
      simplex project list | head -1
      ```
      Pass: `OK active_project cleared — branch mode (the brain's branch picks the project); start a new session (/clear or a fresh claude)`, then `active_project: none (branch mode)` <!-- src: cli.py _project_clear, _project_list -->
      Fail: an `ERROR` line, a `NOTE generated files remain …` line (avionics-software generates nothing), or
      `active_project: avionics-software` still.

- [ ] **D2. Doctor is back to its baseline.**
      ```
      simplex doctor | grep -E "active project|generation record|RESULT"
      ```
      Pass: `[ OK ] branch: develop — no active project (brain/SIMP mode)`, `[ OK ] active project: none — branch mode`, `[ OK ] generation record: none (nothing generated)`,
      `RESULT: HEALTHY with 2 warning(s)` <!-- src: doctor.py check_active_project, check_generation_record -->
      Fail: 3 or more warnings, or any `[FAIL]`.

---

## E. The old branch path still works (live checkout)

The agent ran this in a copy of the brain. This is the same thing on the real checkout. Close every other
Claude session in the brain first: a checkout moves their code under them. The way back to a brain branch is
`--clear` (D1), `simplex project clean --all`, then the checkout; avionics-software generated nothing, so the clean
has nothing to remove.

- [ ] **E1. On the avionics-software branch, with no setting, the branch picks the project.**
      ```
      simplex project clean --all && git checkout avionics-software && claude
      ```
      Then type: `Quote the Branch line, say whether there is a Project line, and quote the Active Systems line that mentions avionics-software.`
      Pass: `OK nothing generated` printed before Claude starts <!-- src: cli.py _project_clean -->; then
      `` Branch: `avionics-software` ``, no Project line, and
      `- **avionics-software (prefix AVS, branch `avionics-software` — project branch only)**: company repo …`
      (the branch's own systems.md, not the new file).
      Fail: a Project line, or the line `avionics-software (simplex-systems.md)`.

- [ ] **E2. Back to develop.** `/exit` the session, then:
      ```
      git checkout develop && git branch --show-current && simplex project list | head -1
      ```
      Pass: `develop`, then `active_project: none (branch mode)`.
      Fail: any other branch, or a checkout error (paste it here).

---

## Known limits

- The brain branch `avionics-software` keeps its `systems.md` section until step C13 archives the branch; until
  then the two copies must be edited together.
- `simplex-systems.md` exists only on this Mac (excluded from the company repo by design); a new checkout of the
  project needs it written again.
- `simplex doctor`'s `changeover` line still lists avionics-software under "in branch mode": it counts projects
  without a manifest whose brain branch exists, which is true until C13.
- Windows and Linux are not covered: their pilots are C11 and C12.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex project list` | The setting, then the registered projects (read-only) |
| `git -C ~/projects/avionics-software check-ignore …` / `status --short` | Whether the company repo ignores the files (read-only) |
| `simplex project use avionics-software` | Writes `active_project` to the local `database/config.json` |
| `simplex doctor` | The health checks (read-only) |
| `claude` | A Claude Code session: **spends** on your plan like any session |
| `simplex project use --clear` | Removes the setting (generated files stay until `simplex project clean`) |
| `simplex project clean --all` | Removes every project's generated files; prints `OK nothing generated` when there are none |
| `git checkout avionics-software` / `develop` | Switches the brain's branch (safe on this Mac: no branch here tracks `database/config.json`) |

Nothing here writes anything unless a step says so.
