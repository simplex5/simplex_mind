# Local CI — manual tests (SIMP-L3-059)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-10-20_local-ci-manual-tests_reviewed.md`. Ticket SIMP-L3-059 closes only on your marks.

**What changed:** GitHub's cloud CI no longer runs on its own (it cost money on every push). Each machine runs
`simplex ci`, which tests the current commit in a fresh copy and posts a check mark to GitHub. The marks are
`local-ci/macos` from L3 (Mac), `local-ci/linux` from D1 (Linux) and `local-ci/windows` from D2 (Windows).
`merge-master` now refuses unless all three are green on develop's commit.

**Verified against:** 724521c (the code, with docs-only mark inheritance; later commits touch only docs and this checklist)
**Covers:** src/utils/agent_skills/local_ci.py, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/doctor.py, src/simplex_cli/cli.py, .github/workflows/ci.yml
**Branch under test:** develop. This check is only valid on a checkout that carries the code (a different branch
runs different code).

**Order matters:**
- Do sections A to C on L3 (Mac) first, then section D on D1 (Linux) and D2 (Windows).
- C3 and C4 need Linux and Windows to be still unreported, so they must come before D.
- All three machines must test the same commit, so nobody pushes code to develop between C2 and D3. A new code
  commit starts with no check marks; a commit that changes only docs, checklists or top-level .md files keeps the
  marks of the newest commit before it that is green on all three.

## Prerequisites (L3, Mac)

- [ ] A terminal in `/Users/blackstar/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /Users/blackstar/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead of `! simplex ...`, and
      `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `c55640f` or later.

---

## A. The tests

- [ ] **A1. The tests for local CI, doctor, merge-master and the CLI pass.**
      ```
      python -m pytest tests/test_local_ci.py tests/test_doctor.py tests/test_review_workflow.py tests/test_cli.py
      ```
      Pass: the last line reads `143 passed in` followed by the seconds.
      Fail: any `failed` or `error` in that line. Paste it.

## B. Cloud CI no longer runs on its own

- [ ] **B1. The latest develop pushes started no GitHub run.**
      ```
      git log --oneline -3 origin/develop | cut -c1-8; echo ---; gh run list --limit 3 --json headSha --jq '.[].headSha[:7]'
      ```
      Pass: none of the 7-character ids above `---` appears below it. The newest run below is `bf58220` or older.
      Fail: the newest develop commit's id appears below the line. Paste both lists.
      Expected, do not report: `gh workflow view CI` still shows `push:` triggers. That command shows master's copy
      of the file, and master gets the manual-only version at the next merge.

## C. This machine: L3 (Mac)

- [ ] **C1. Doctor sees gh.**
      ```
      simplex doctor | grep "local ci"
      ```
      Pass: <!-- src: doctor.py local ci check --> `[ OK ] local ci: gh logged in (reports as local-ci/macos)`.
      Fail: `[WARN] local ci: …`. Run `gh auth login`, then repeat.

- [ ] **C2. `simplex ci` tests this commit and posts the macOS check mark.** This takes about a minute.
      ```
      date -u +%Y-%m-%dT%H:%M:%SZ; simplex ci
      ```
      Pass, in this order: <!-- src: local_ci.py run_ci, report_record -->
      - `[ OK ] ruff`
      - `[ OK ] pytest 1475 passed`, or more tests if develop moved on
      - `[ OK ] fresh-clone`
      - `[SKIP] bootstrap not asked (--bootstrap)`
      - `RESULT: GREEN — L3 py3.13…`
      - `OK reported local-ci/macos success for <the 12 characters from its first line> on simplex5/simplex_mind`

      The first line reads `local CI <12 characters> (HEAD) as local-ci/macos on L3, python …`. Those 12 characters are the
      commit under test: write them here: ____ . The time printed above it is your start time. Write it here: ____
      Fail: `RESULT: RED`, or a `WARN not reported` line. Paste the lines.
      Expected, do not report: `[SKIP] bootstrap`. The installer check runs only with `simplex ci --bootstrap`,
      because it downloads packages into your caches each time.

- [ ] **C3. `simplex ci status` shows macOS green and the other two missing.**
      ```
      simplex ci status; echo "exit=$?"
      ```
      Pass: <!-- src: local_ci.py status_cmd -->
      - the `local-ci/macos` row reads `success` with a time at or after your C2 start time;
      - the next rows read `local-ci/linux    not reported` and `local-ci/windows  not reported`;
      - then `missing/red: linux, windows` and `exit=1`.

      Fail: the macOS time is before your C2 start time (the step then shows an older post), or a row reads
      `failure`.

- [ ] **C4. merge-master refuses and changes nothing.**
      ```
      M=$(git rev-parse --short master); python src/utils/agent_skills/git_commit.py merge-master; echo "exit=$? branch=$(git branch --show-current) master before=$M after=$(git rev-parse --short master)"
      ```
      Pass: <!-- src: git_commit.py cmd_merge_master -->
      - `[git_commit] local CI not green on develop <the first 7 characters you wrote in C2> — not merging: linux not reported, windows not reported. Run 'simplex ci' on each machine for this commit (see 'simplex ci status'), or pass --skip-ci-check to override.`
      - then `exit=1 branch=develop`, with `master before` and `after` the same id.

      Fail: any merge output, or the two master ids differ.

- [ ] **C5. GitHub shows the check mark.** Print the commit's page address, then open it in your browser:
      ```
      echo "https://github.com/simplex5/simplex_mind/commit/$(git rev-parse HEAD)"
      ```
      Pass: next to the commit there is a status entry `local-ci/macos` with a green tick. Its text starts with `L3 py3.13`.
      Fail: no status entry. Write what you see.

## D. The other two machines

Do D1 on D1 (Linux) and D2 on D2 (Windows), each in its own `simplex_mind` folder, on `develop`, after `git pull`.
Each machine must test the commit you wrote in C2: after the pull, `git rev-parse --short=12 HEAD` must print it.

- [ ] **D1. D1 (Linux) posts its check mark.** In a terminal in D1's `simplex_mind` folder:
      ```
      git checkout develop && git pull && venv/bin/simplex doctor | grep "local ci"
      ```
      If that prints `[WARN] local ci: …`, run `gh auth login` once and repeat the doctor command.
      Then:
      ```
      venv/bin/simplex ci
      ```
      Pass: `RESULT: GREEN — D1 py3…` then `OK reported local-ci/linux success for <the commit from C2> on simplex5/simplex_mind`.
      Fail: `RESULT: RED` or `WARN not reported`. Paste the lines.

- [ ] **D2. D2 (Windows) posts its check mark.** In Git Bash in D2's `simplex_mind` folder:
      ```
      git checkout develop && git pull && venv/Scripts/simplex.exe doctor | grep "local ci"
      ```
      If that prints `[WARN] local ci: …`, run `gh auth login` once and repeat the doctor command.
      Then:
      ```
      venv/Scripts/simplex.exe ci
      ```
      Pass:
      - `[SKIP] bootstrap …` (bootstrap is macOS/Linux only);
      - `RESULT: GREEN — D2 py3…`;
      - `OK reported local-ci/windows success for <the commit from C2> on simplex5/simplex_mind`.

      Fail: `RESULT: RED` or `WARN not reported`. Paste the lines.

- [ ] **D3. All three green.** Back on L3 (Mac):
      ```
      simplex ci status; echo "exit=$?"
      ```
      Pass: three `success` rows (macos, linux, windows), then `all three green` and `exit=0`. If develop has
      moved on since C2 by commits that change only docs or checklists, the line under the header reads
      `marks from <the commit you wrote in C2> — later commits change only docs, checklists or top-level .md files`.
      Fail: any `not reported` or `failure` row, or `exit=1`.

---

## Known limits

- **Green merge-master:** the merge when all three are green is covered by the tests only. Running it here would
  really merge develop into master; do that when you actually want a master merge.
- **`--skip-ci-check`:** the override is tested only by the automated tests (A1), for the same reason.
- **`--bootstrap`:** the installer run is not covered here. Try `simplex ci --bootstrap` on L3 (Mac) or D1 (Linux)
  when you want it; it downloads packages into your pip and model caches.
- **No live failure:** a real red run posting `failure` to GitHub is not covered, since it would need a broken
  commit. The tests cover it.
- Accepted limit (SIMP-L3-059 F3): the test steps drop a fixed list of variables (SIMPLEX_PROJECT and the CLAUDE_*
  names the brain reads), not every CLAUDE_* variable; none left steers a run today.
- Accepted limit (SIMP-L3-059 F5): merge-master's CI lines show a 7-character sha, while its last line uses git's
  `--short`, which can be longer.
- Accepted limit (SIMP-L3-059 F9): `simplex doctor` asks GitHub whether gh can reach the API, so that one doctor
  line needs the network (a WARN offline).
- Accepted limit (SIMP-L3-059 F10): each machine tests only its own venv's Python version. The Python 3.10 floor is
  tested only when the manual cloud CI is run (`gh workflow run CI --ref develop`, which costs Actions minutes).
- Accepted limit (SIMP-L3-059 F11): when gh fails for another reason (server error, no network), doctor's warning
  headline still says "not found / not logged in". The line under it shows gh's real error.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `python -m pytest <files>` | Runs the named test files; writes nothing outside temp folders |
| `git log`, `gh run list` | Read-only listings of commits and GitHub CI runs |
| `simplex doctor` | Health checks; read-only (one call to GitHub's API) |
| `simplex ci` | Tests HEAD in a temp clone, writes `database/ci/<sha>-<os>.json`, **posts a commit status to GitHub** (free, no Actions minutes) |
| `simplex ci status` | Reads the three commit statuses from GitHub; read-only |
| `git_commit.py merge-master` | Merges develop into master; in C4 it refuses before doing anything |
| `gh auth login` | Logs gh in to GitHub, once per machine |
| `gh workflow run CI --ref develop` | Not used here: starts the cloud CI by hand, **spends Actions minutes** |

Nothing here writes anything unless a step says so.
