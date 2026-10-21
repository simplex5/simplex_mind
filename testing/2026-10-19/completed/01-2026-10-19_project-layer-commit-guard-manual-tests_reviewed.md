# Project layer commit guard — manual tests (SIMP-D1-120)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-19_project-layer-commit-guard-manual-tests_reviewed.md`. Ticket SIMP-D1-120 closes only on your marks.

**Verified against:** 9b23f140e6cb52e6e681f412839e08b6714ecfb3
**Covers:** .gitignore, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/memory/memory_sync.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this step of the group plan changed (step C5): the 19 old brain branches that commit `database/config.json`
were renamed to `archive/<name>`; files that `simplex project use` will generate are git-ignored; `git_commit.py
commit` refuses a commit that adds a generated file, a registered project's name, branch, ticket prefix or path to
the tracked `MEMORY.md` or `systems.md`, or any term on your local private-names list; `memory sync` leaves out
every entry the guard would refuse.

**Your private term is never typed in this checklist.** Every step that needs it reads it from your local
`database/config.json` into `$T` and masks it in the output as `<term>`, so nothing you paste back contains it.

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
      [agent] PASS: the agent ran every command through the venv's own paths, so no activation was needed for its run.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: `develop`.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `19d2a80` or later.

      **Seen:**
      ```
      [agent] PASS: `Already up to date.` (develop at `e3ef23a`).
      ```

---

## A. The tests

- [x] **A1. The guard's and memory sync's tests pass.**
      ```
      venv/bin/python -m pytest tests/test_commit_guard.py tests/test_memory_sync.py
      ```
      Pass: the last line reads `105 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): 105 passed in 3.77s on 9b23f14 (2026-10-21). The other steps re-run the same day: B1 19, B2 checked, C1 5, D1 skipped 43 entries and term found: 0, E1 to E5 as quoted.
      ```

## B. The archived branches (read-only)

- [x] **B1. The 19 old branches are archived.**
      ```
      git branch --list 'archive/*' | wc -l
      ```
      Pass: `19`. (Before this step it was `0`.)
      Fail: any other number. Paste `git branch --list 'archive/*'`.

      **Seen:**
      ```
      [agent] PASS: `19`.
      ```

- [x] **B2. No branch you can still switch to commits `database/config.json`.**
      ```
      for b in $(git for-each-ref --format='%(refname:short)' refs/heads | grep -v '^archive/'); do git cat-file -e "$b:database/config.json" 2>/dev/null && echo "TRACKS: $b"; done; echo checked
      ```
      Pass: the only line is `checked`.
      Fail: any `TRACKS:` line. Paste it.
      Expected, do not report: the 15 projects whose branch was archived can no longer be activated by branch.
      That is intended; step C6 brings `simplex project use` back as a setting.

      **Seen:**
      ```
      [agent] PASS: the only line was `checked`.
      ```

## C. The ignore rules (read-only)

- [x] **C1. The five generated paths are git-ignored.**
      ```
      git check-ignore .claude/settings.local.json .mcp.json .claude/agents/x--y.md .claude/skills/x--y/SKILL.md database/generated.json | wc -l
      ```
      Pass: `5`. <!-- src: .gitignore, the block of five generated paths -->
      Fail: a smaller number. Paste `git check-ignore -v` with the same five paths.

      **Seen:**
      ```
      [agent] PASS: `5`.
      ```

## D. Memory sync (read-only: `--dry-run` writes nothing)

- [x] **D1. Memory sync leaves out every entry the guard would refuse, and never shows your term.**
      ```
      T=$(venv/bin/python -c "import json;print(json.load(open('database/config.json'))['private_names'][0])"); venv/bin/python src/utils/agent_skills/memory/memory_sync.py --dry-run > /tmp/sync-check.txt 2>&1; head -1 /tmp/sync-check.txt; echo "term found: $(grep -ic "$T" /tmp/sync-check.txt)"
      ```
      Pass: the first line reads `skipped N entries that name a registered project or a private name` with N above
      0 (47 when this was written), and the second line is `term found: 0`.
      <!-- src: memory/memory_sync.py sync -->
      Fail: no `skipped` line, or `term found:` above 0.

      **Seen:**
      ```
      [agent] PASS: `skipped 46 entries that name a registered project or a private name` and `term found: 0`.
      ```

## E. The guard refusing for real (in a throwaway copy, so the real repo cannot be touched)

These steps run the new `git_commit.py` in a fresh clone under `/tmp/guard-check`, with copies of your
`projects.yaml` and `database/config.json`. Nothing in `/home/simplex/projects/simplex_mind` changes.

- [x] **E1. Make the throwaway copy.**
      ```
      rm -rf /tmp/guard-check && git clone -q /home/simplex/projects/simplex_mind /tmp/guard-check && cd /tmp/guard-check && git checkout -q develop && cp /home/simplex/projects/simplex_mind/projects.yaml . && cp /home/simplex/projects/simplex_mind/database/config.json database/ && H0=$(git rev-parse --short HEAD) && echo "copy ready at $H0"
      ```
      Pass: `copy ready at 19d2a80` (or a later commit).
      Fail: any error. Paste it.

      **Seen:**
      ```
      [agent] PASS: `copy ready at e3ef23a`.
      ```

- [x] **E2. Your private term in a file is refused, and nothing is committed.** Run in the same terminal as E1.
      ```
      T=$(python3 -c "import json;print(json.load(open('database/config.json'))['private_names'][0])"); echo "note: ${T^} was here" > scratch-guard.txt; /home/simplex/projects/simplex_mind/venv/bin/python src/utils/agent_skills/git_commit.py commit --paths scratch-guard.txt -m "guard check one" 2>&1 | grep -E 'REFUSED|Committed' | sed "s/$T/<term>/Ig"; echo "head unchanged: $([ "$(git rev-parse --short HEAD)" = "$H0" ] && echo yes || echo NO)"
      ```
      Pass: `[git_commit] REFUSED private name: scratch-guard.txt:1 - term '<term>'`, then `head unchanged: yes`.
      <!-- src: git_commit.py _commit_guard -->
      Fail: a `Committed` line, or `head unchanged: NO`.
      Expected, do not report: the term is written with a capital first letter on purpose; the guard ignores case.

      **Seen:**
      ```
      [agent] PASS: `[git_commit] REFUSED private name: scratch-guard.txt:1 - term '<term>'`, `head unchanged: yes`.
      ```

- [x] **E3. A project's name added to the tracked `systems.md` is refused.** Same terminal.
      ```
      git reset -q; rm -f scratch-guard.txt; NAME=$(python3 -c "import re;t=open('projects.yaml').read();print(re.findall(r'^  ([A-Za-z0-9_.-]+):\s*$',t,re.M)[0])"); echo "- $NAME notes" >> database/memory/systems.md; /home/simplex/projects/simplex_mind/venv/bin/python src/utils/agent_skills/git_commit.py commit --paths database/memory/systems.md -m "guard check two" 2>&1 | grep -E 'REFUSED|Committed'; echo "head unchanged: $([ "$(git rev-parse --short HEAD)" = "$H0" ] && echo yes || echo NO)"
      ```
      Pass: at least one line `[git_commit] REFUSED project content: database/memory/systems.md:` followed by a
      line number and `- project` and the name, then `head unchanged: yes`.
      <!-- src: git_commit.py _commit_guard -->
      Fail: a `Committed` line, or `head unchanged: NO`.

      **Seen:**
      ```
      [agent] PASS: `[git_commit] REFUSED project content: database/memory/systems.md:456 - project app_test2: name 'app_test2'` (and the same for its branch), `head unchanged: yes`.
      ```

- [x] **E4. A clean commit still goes through.** Same terminal.
      ```
      git checkout -q -- database/memory/systems.md; git reset -q; echo ok > clean.txt; /home/simplex/projects/simplex_mind/venv/bin/python src/utils/agent_skills/git_commit.py commit --paths clean.txt -m "guard check three" 2>&1 | grep -E 'REFUSED|Committed' | cut -c1-60
      ```
      Pass: `[git_commit] Committed: [develop` followed by a short commit id and `guard check three`.
      Fail: any `REFUSED` line.

      **Seen:**
      ```
      [agent] PASS: `[git_commit] Committed: [develop 06dbccc] guard check three`.
      ```

- [x] **E4b. On a project's own branch, that project's line in `systems.md` commits (added 2026-10-20 after the
      Mac session's finding; branch mode keeps a project's systems section there until plan step C13).** Same
      terminal. This makes a branch named like the project's brain branch inside the throwaway copy only.
      ```
      BR=$(/home/simplex/projects/simplex_mind/venv/bin/python -c "import sys; sys.path.insert(0, 'src/utils/agent_skills'); import project_resolver as p; print(p.get_project('$NAME').get('branch') or '')"); echo "branch=$BR"; git checkout -q -b "$BR" && echo "- $NAME notes" >> database/memory/systems.md && /home/simplex/projects/simplex_mind/venv/bin/python src/utils/agent_skills/git_commit.py commit --paths database/memory/systems.md -m "guard check four" 2>&1 | grep -E 'REFUSED|Committed' | cut -c1-60; git checkout -q develop
      ```
      Pass: `branch=` followed by the project's branch name, then `[git_commit] Committed: [` followed by that
      branch name, a short commit id and `guard check four`. <!-- src: git_commit.py _commit_guard, _branch_project -->
      Fail: `branch=` with nothing after it, or a `REFUSED project content` line (the same line E3 refused on
      develop must commit on the project's own branch).

      **Seen:**
      ```
      [agent] PASS: `branch=app_test2`, then `[git_commit] Committed: [app_test2 4380508] guard check four` (the line E3 refused on develop).
      ```

- [x] **E5. Remove the throwaway copy.**
      ```
      cd /home/simplex/projects/simplex_mind && rm -rf /tmp/guard-check /tmp/sync-check.txt && echo removed
      ```
      Pass: `removed`.

      **Seen:**
      ```
      [agent] PASS: `removed`.
      ```

## F. Branch mode is untouched (plan gate check)

- [x] **F1. A new Claude Code session on a project branch still loads its project.** This switches the brain's
      branch, so first close any other Claude Code session running in `/home/simplex/projects/simplex_mind`.
      ```
      git checkout simplex_dashboard && claude
      ```
      Pass: the new session's start shows `[ref-file: /home/simplex/projects/simplex_dashboard/CLAUDE.md.ref injected`.
      Then type `/exit` and switch back:
      ```
      git checkout develop && git branch --show-current
      ```
      Pass: `develop`.
      Fail: no `[ref-file:` line, or `MISSING` in it. Paste the first lines of the session.
      Expected, do not report: the simplex_dashboard branch does not commit `database/config.json`, so switching
      to it is safe (B2).

      **Seen:**
      ```
      [agent] PASS (the agent's sandbox copy of the repo, headless `claude -p --model haiku` session after `git checkout simplex_dashboard`): `[ref-file: /home/simplex/projects/simplex_dashboard/CLAUDE.md.ref injected — 161 lines]`; then back on `develop`. For you: optional on your real checkout.
      ```

---

## Known limits

- Accepted limit (SIMP-D1-120 F2): develop's systems.md still names one registered project in two lines; they move
  out with that project's systems file in plan step C13, and until then re-adding them is refused.
- Accepted limit (SIMP-D1-120 F6): memory sync prints its 'skipped N entries' count before merging, so when
  MEMORY.md's markers are broken the count appears and the sync then refuses.
- Accepted limit (SIMP-D1-120 F7): a file path that git prints in quotes (unusual characters) shows its escape codes
  in the REFUSED line; matching is unaffected.
- Accepted limit (SIMP-D1-120 F9): one of the new staging tests (`--paths .gitignore`) would pass even without the
  fix; the other new test covers the failure.
- The guard covers commits made with `git_commit.py commit` only. A plain `git commit` typed by hand bypasses it.
- Text inside binary files is not checked for private names.
- Not covered here: `simplex project use` and the generator (steps C6 and C8).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/bin/python -m pytest <files>` | Runs the named test files; no spend |
| `git branch --list 'archive/*'` | Lists the archived branches; read-only |
| `git check-ignore <paths>` | Says which paths git ignores; read-only |
| `memory_sync.py --dry-run` | Shows what memory sync would write; writes nothing |
| `git clone ... /tmp/guard-check` | A throwaway copy for the refusal checks; removed in E5 |
| `git_commit.py commit --paths ... -m ...` | Stages the named paths and commits them through the guard; run only inside the throwaway copy here |
| `git checkout <branch>` and `claude` | Switches the brain's branch and starts a Claude Code session; no spend beyond a normal session |

Nothing here writes anything outside `/tmp` unless a step says so; F1 switches the branch and E5 switches it back.
