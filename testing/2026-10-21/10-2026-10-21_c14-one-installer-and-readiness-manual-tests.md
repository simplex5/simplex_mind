# C14 one installer and readiness — manual tests (SIMP-L3-050)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `10-2026-10-21_c14-one-installer-and-readiness-manual-tests_reviewed.md`. Ticket SIMP-L3-050 closes only on your marks.

What C14 changed (group plan step C14, your choices in memory #276):
- `scripts/bootstrap.sh` is the one installer on macOS, Linux and Windows (Windows runs it in Git Bash).
- On Windows every hook runs the venv's `venv/Scripts/python.exe` when it exists, else `py` (ruling #278).
- `setup_windows_tasks.ps1` registers the weekly audit only with `-WithAudit`, and leaves an existing audit task in place.
- Doctor has two new checks, `statusline` and `memory tree`, for 32 checks in all.
- CI's bootstrap job and `simplex ci --bootstrap` now also switch a fixture project on and off with `scripts/readiness_check.sh`.

**Verified against:** f0e4948668e0d6265c38767119dd2413e70b1b84
**Covers:** scripts/bootstrap.sh, scripts/setup_windows_tasks.ps1, scripts/readiness_check.sh, src/utils/agent_skills/doctor.py, src/utils/agent_skills/memory/memory_tree.py, src/utils/agent_skills/local_ci.py, .claude/settings.json, .github/workflows/ci.yml, SETUP.md, SETUP-WINDOWS.md, tests/fixtures/readiness-project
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
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `658c16a` or later.

---

## A. Doctor's two new checks (read-only)

- [ ] **A1. Doctor runs 32 checks, and both new ones are OK on this Mac.**
      ```
      simplex doctor | grep -E "doctor —|statusline|memory tree"
      ```
      Pass: three lines: `simplex_mind doctor — 32 checks`,
      `[ OK ] statusline: ~/.claude/statusline.sh matches scripts/statusline.sh`, and
      `[ OK ] memory tree: N node(s), P of A active memories placed` (your own counts).
      <!-- src: doctor.py check_statusline, check_memory_tree -->
      Fail: a different count, or WARN on either line. Paste the lines.

- [ ] **A2. The statusline check warns when the live copy differs from the repo's.** This step uses a throwaway home
      folder, so your real `~/.claude` is not touched.
      ```
      T=$(mktemp -d) && mkdir -p "$T/.claude" && cp scripts/statusline.sh "$T/.claude/" && echo "# changed" >> "$T/.claude/statusline.sh" && HOME="$T" simplex doctor | grep -A1 "statusline"; rm -rf "$T"
      ```
      Pass: `[WARN] statusline: ~/.claude/statusline.sh differs from scripts/statusline.sh` and, on the next line,
      `-> copy the one you want over the other: cp scripts/statusline.sh ~/.claude/statusline.sh (an edit made in the live copy goes the other way and is committed)`.
      <!-- src: doctor.py check_statusline -->
      Fail: `[ OK ]` or `[FAIL]`. The statusline is optional, so this check never FAILs.

- [ ] **A3. The memory tree check reports "not built" on a database from before the tree.** This reads a backup copy
      taken on 2026-10-15 before the tree was loaded, read-only.
      ```
      venv/bin/python -c "import sys; sys.path.insert(0, 'src/utils/agent_skills/memory'); import memory_tree as t; from pathlib import Path; s = t.tree_status(Path('database/backups/20261015-223510Z/memory.db')); print('built', s['built'], 'active', s['active'], 'nodes', s['nodes'])"
      ```
      Pass: a line starting `built False active` with a number above 0, then `nodes 0`.
      <!-- src: memory_tree.py tree_status -->
      Fail: `built True`, or an error. Paste the line.

## B. The installer and the readiness run, on macOS (a throwaway clone)

These steps make a fresh clone of develop in a temporary folder and install into it. They touch neither your brain
nor your crontab (`--no-cron`). B1 downloads packages and takes a few minutes.

- [ ] **B1. The installer runs end to end in a fresh clone.**
      ```
      B=$(mktemp -d) && git clone -q -b develop /Users/blackstar/projects/simplex_mind "$B/brain" && cd "$B/brain" && scripts/bootstrap.sh --machine C1 --no-cron --stay-on-branch < /dev/null | grep -E "^==>|RESULT|initialized"; echo "B=$B"
      ```
      Pass: nine `==>` lines from `==> 1/9  git branch` to `==> 9/9  mark onboarded + health check`, step 8 reading
      `==> 8/9  scheduled jobs (cron / Task Scheduler)`, then `RESULT: HEALTHY with N warning(s)` and
      `simplex_mind is initialized on machine C1.` <!-- src: scripts/bootstrap.sh step, closing echo -->
      Expected, do not report: a line `no transcript directory resolves for the simplex_mind repo (…/brain) …` and
      warnings in the RESULT count. The throwaway clone has never had a Claude Code session, so ingest has nothing to
      find there.
      Fail: a `bootstrap: FAILED — …` line. Paste it.
      Write the `B=` folder here: ____

- [ ] **B2. The readiness run switches the fixture project on and off in that clone.** Same terminal as B1 (it is
      still inside the clone).
      ```
      scripts/readiness_check.sh | tail -3
      ```
      Pass: the last line is `READINESS: PASS`. <!-- src: scripts/readiness_check.sh -->
      Fail: `READINESS: FAIL - <step>`. Paste the three lines.

- [ ] **B3. The readiness run refuses in your real brain.** It refuses before it does anything, because your brain is
      not the CI machine C1.
      ```
      cd /Users/blackstar/projects/simplex_mind && scripts/readiness_check.sh; echo "exit=$?"; rm -rf "$B"
      ```
      Pass: `readiness_check: refused — projects.yaml says machine: L3, not C1. This check`, then
      `READINESS: FAIL - refused: machine L3, not C1` and `exit=1`. <!-- src: scripts/readiness_check.sh -->
      Expected, do not report: the word FAIL here is the refusal working.
      Fail: anything starting `READINESS: PASS`, or any `OK active_project` line (it must not switch anything on).

## C. Local CI on this Mac

- [ ] **C1. The macOS local CI mark for the C14 commit is green, with the installer and readiness run.**
      ```
      simplex ci status --ref 658c16a
      ```
      Pass: a line for `local-ci/macos` reading `success`. <!-- src: local_ci.py status_cmd -->
      Expected, do not report: `local-ci/linux` and `local-ci/windows` say `not reported` until D1 and D2 run it, so
      the last line is `missing/red: linux, windows`.
      Fail: `local-ci/macos` missing or `failure`.

## D. One procedure in the guides

- [ ] **D1. SETUP.md has one Initialize for every OS, and step 5 offers both project paths.**
      ```
      grep -n "^## Initialize" SETUP.md; grep -A4 "Step 5 — Offer the projects" SETUP.md
      ```
      Pass: `36:## Initialize (macOS, Linux, Windows)`, then the step 5 paragraph starting `**Step 5 — Offer the
      projects.**` that links both `[Add a project](#add-a-project)` and
      `[Use an existing project on this machine](#use-an-existing-project-on-this-machine)`. Then read SETUP-WINDOWS.md's top section and confirm it sends you to `scripts/bootstrap.sh` in
      Git Bash, with no hand-typed venv steps left. <!-- src: SETUP.md, SETUP-WINDOWS.md -->
      Fail: a separate Windows command list, or a step 5 without both links.

## E. On the Windows machine (D2)

These run on D2. Pulling develop there changes which Python its hooks run (`py` → the venv's python.exe), so E1 comes
before Claude Code is restarted on D2.

- [ ] **E1. Before restarting Claude Code on D2: the venv has the requirements.** In Git Bash in D2's brain folder,
      after `git pull`:
      ```
      venv/Scripts/python.exe -c "import yaml, fastembed; print('ok')"
      ```
      Pass: `ok`. Fail: `ModuleNotFoundError`. Then run
      `venv/Scripts/python.exe -m pip install -r requirements.txt` before restarting Claude Code.

- [ ] **E2. A new Claude Code session on D2 starts normally and doctor names the venv's python.exe.**
      ```
      venv/Scripts/simplex.exe doctor | grep -E "brain python|RESULT"
      ```
      Pass: `[ OK ] brain python: …venv…python.exe (3.x, -S ok)` and `RESULT: HEALTHY`, and the new session showed its
      digest as usual. <!-- src: doctor.py check_brain_python, _brain_python -->
      Fail: `py, as the hooks run it on Windows` in the line, or no digest in the new session.

- [ ] **E3. Local CI with the installer and readiness on Windows.**
      ```
      venv/Scripts/simplex.exe ci --bootstrap
      venv/Scripts/simplex.exe ci status --ref HEAD
      ```
      Pass: the first command prints `[ OK ] bootstrap (…s)`, a `RESULT: GREEN — D2 …` line and
      `OK reported local-ci/windows success for …`; the second shows `local-ci/windows  success`.
      <!-- src: local_ci.py step_bootstrap, run_ci, status_cmd -->
      The bootstrap step is green only when `scripts/readiness_check.sh` exited 0, which it does only right after
      printing `READINESS: PASS`; a green run does not print that log (it is shown only when a step fails).
      <!-- src: readiness_check.sh, local_ci.py step_bootstrap -->
      Expected, do not report: `ci status` also prints `missing/red: macos, linux` and exits 1 when only D2 has
      tested this commit; the other machines report their own.
      Expected, do not report: `simplex ci run --bootstrap` is refused (`unrecognized arguments: run`):
      `simplex ci` already means `run` (ticket SIMP-D2-195).
      Fail: the bootstrap step fails; paste its last lines (the first time the installer runs on Windows).

---

## Known limits

- The cloud workflow (Actions → CI) has not been run: it is manual and billed. Its Windows bootstrap job also depends
  on the py launcher finding the Python that `setup-python` installs, which only a cloud run shows.
- Nothing in this change has run on Windows yet: section E is the first Windows run. The hook arm's file test on a
  backslashed project path and the installer's `cygpath` conversion were judged by reading in three reviews.
- Linux (D1) runs `simplex ci --bootstrap` at its gate; it is not part of this checklist.
- SIMP-L3-044's digest line, CLAUDE.md walk-through and SETUP step for building the memory tree are not part of C14;
  only its tree check is.
- SIMP-L3-075 (low): `agent_bench`'s Git Bash path is not checked to exist, so a stale `CLAUDE_CODE_GIT_BASH_PATH`
  passes local CI's Git Bash refusal and fails later with a less clear message.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex doctor` | The 32 read-only health checks |
| `HOME=<tmp> simplex doctor` | Doctor reading a throwaway home folder (A2 only) |
| `venv/bin/python -c "… tree_status(…)"` | Reads a memory.db copy read-only (A3) |
| `git clone -b develop …` + `scripts/bootstrap.sh --machine C1 --no-cron --stay-on-branch` | Fresh install in a temp folder; downloads packages, no crontab (B1) |
| `scripts/readiness_check.sh` | Switches the fixture project on and off; refuses unless machine is C1 (B2, B3) |
| `simplex ci status --ref <sha>` | Reads the local CI marks from GitHub (read-only) |
| `simplex ci --bootstrap` | Local CI with the installer and readiness; posts a GitHub commit status for a pushed commit (E3) |
| `venv/Scripts/python.exe -m pip install -r requirements.txt` | Only if E1 fails, on D2 |

Nothing here writes anything unless a step says so.
