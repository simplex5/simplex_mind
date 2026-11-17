# Manual tests: agent papers live inside the repository (SIMP-D1-088, SHOP-D1-363)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: the agent pass marked all 12 steps pass and none is left for the user; papers in <repo>/.work/<TICKET-ID>/ have been in daily use since October (every delegated ticket's briefs and reports live there). No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

**Verified against:** brain `718535c` on `app_test2` (A1 and A4 corrected on 2026-10-20 against `7df19a6` on `app_test2`) (the same change is `5bd5ead` on `develop`) for A and B; brain `62c13ca` on `develop` for C; project `49aaf41` on `feature/SHOP-D1-274-pantry-rebuild`
**Covers:** `src/utils/agent_skills/review_package.py`, `.claude/skills/delegated-work/SKILL.md`, `src/utils/agent_skills/agent_guard.py`, `.gitignore`, `.claude/settings.json`; in app_test2: `.gitignore`, `.eslintignore`, `jest.config.js`, `tsconfig.json`, `metro.config.js`, `CLAUDE.md.ref`
**Branch under test:** brain `app_test2` (the hooks of a Shop Smart session run from it) and app_test2 `feature/SHOP-D1-274-pantry-rebuild`. These checks are valid only on checkouts carrying those commits; `master` was left as it is, at your word.

What changed, in one line: briefs, reports and review diffs for a ticket now go to `.work/<TICKET-ID>/` inside the repository the ticket belongs to (git ignores the folder) instead of `~/.simplex-work/`.

## Prerequisites

Run every command in a terminal (macOS/Linux). Inside a Claude session, prefix a command with `!` and use `venv/bin/simplex` for `simplex`.

```bash
cd ~/projects/simplex_mind && source venv/bin/activate && git branch --show-current
```
**Pass:** prints `app_test2`. **Fail:** any other branch: run `git checkout app_test2` first.

Sections A and B need no pull: `app_test2` is local. Section C has its own pull step on `develop`.

## A. The change

- [ ] A1. The tests of the two changed tools pass.
  ```bash
  cd ~/projects/simplex_mind && python -m pytest tests/test_review_package.py tests/test_agent_guard.py
  ```
  **Pass:** the last line starts `73 passed in` (65 at 718535c; the evening fix of 334ebbc, merged by 7df19a6, added 8 tests). **Fail:** any `failed` or `error` count.

- [ ] A2. The old folder outside the projects is gone.
  ```bash
  ls ~/.simplex-work
  ```
  **Pass:** `ls: cannot access '/home/<you>/.simplex-work': No such file or directory`. **Fail:** a listing.

- [ ] A3. The Shop Smart papers are inside the project, and git does not see them.
  ```bash
  ls ~/projects/app_test2/.work && git -C ~/projects/app_test2 check-ignore -v .work/SHOP-D1-289 && git -C ~/projects/app_test2 status --short .work | wc -l
  ```
  **Pass:** the listing shows `SHOP-D1-289 SHOP-D1-290 SHOP-D1-337 SHOP-D1-346 SHOP-D1-347 SHOP-D1-348 SHOP-D1-349`, then `.gitignore:101:/.work/	.work/SHOP-D1-289`, then `0`. **Fail:** no listing, no `.gitignore` line, or a number above 0.
  <!-- src: app_test2 .gitignore line 101 -->

- [ ] A4. The review tool makes a ticket's folder in its own project.
  ```bash
  cd ~/projects/simplex_mind && simplex review-package --ticket SHOP-D1-290 --init --repo ~/projects/app_test2
  ```
  **Pass:** the first line is `scratch: /home/<you>/projects/app_test2/.work/SHOP-D1-290`; the second is `checkout: /home/<you>/projects/app_test2`; the third starts `base:`. **Fail:** a path under `.simplex-work`, or an `ERROR` line.
  <!-- src: review_package.py main, ticket_dir -->

- [ ] A5. The tool refuses to write a paper where git would track it.
  ```bash
  cd ~/projects/simplex_mind && simplex review-package --ticket SHOP-D1-290 --repo ~/projects/app_test2 --base HEAD~1 --head HEAD --out ~/projects/app_test2/docs/check-review.diff || echo "refused, exit=$?"; ls ~/projects/app_test2/docs/check-review.diff
  ```
  **Pass:** `ERROR refusing to write where git would track it: /home/<you>/projects/app_test2/docs/check-review.diff (papers are never committed; add `.work/` to /home/<you>/projects/app_test2/.gitignore)`, then `refused, exit=2`, then `ls: cannot access … No such file or directory`. **Fail:** a `wrote …` line, or the file exists.
  <!-- src: review_package.py _refuse_tracked -->
  Expected, do not report: the message suggests adding `.work/` to `.gitignore` even though the file was aimed at `docs/`. The suggestion is the general fix; the point of the step is the refusal.

- [ ] A6. Jest and TypeScript leave the papers out (phase 3's papers alone hold 134 copies of test files).
  ```bash
  cd ~/projects/app_test2 && npx jest --listTests | grep -c "/.work/"; npx tsc --listFilesOnly | grep -c "/.work/"
  ```
  **Pass:** `0` twice. **Fail:** any number above 0.

## B. What to read

- [ ] B1. The brain's rule names the new place.
  ```bash
  cd ~/projects/simplex_mind && grep -n "<repo>/.work/<TICKET-ID>/" CLAUDE.md
  ```
  **Pass:** two lines: one starting `The scratch folder, ` (under Delegated Work) and the `review_package.py` line of the file tree. Read the first: it says the folder is ignored by git and that a project's tools leave `.work/` out. **Fail:** no line, or a line that still names `~/.simplex-work`.

## C. The fix of 2026-10-15 evening (findings F1 to F5): run on develop

These steps check code that is on `develop` only (pushed to origin the same evening). Run them on a checkout of `develop`, for example the other computer after a pull. The steps in A and B above stay valid on `app_test2`.

```bash
cd ~/projects/simplex_mind && git checkout develop && git pull && source venv/bin/activate && git log --oneline -1 --grep "SIMP-D1-088 F1"
```
**Pass:** one line starting with the commit that names `SIMP-D1-088 F1`. **Fail:** no line: the pull did not bring the fix.

- [ ] C1. The tests of the two tools pass with the fix.
  ```bash
  cd ~/projects/simplex_mind && python -m pytest tests/test_review_package.py tests/test_agent_guard.py
  ```
  **Pass:** the last line starts `73 passed in`. **Fail:** any `failed` or `error` count, or `65 passed` (the code before the fix).

- [ ] C2. Run from another git folder, the tool takes the base from the ticket's own checkout (F1).
  ```bash
  mkdir -p /tmp/rp-check && cd /tmp/rp-check && git init -q && git commit -q --allow-empty -m check; OUT=$(simplex review-package --ticket SIMP-L1-999 --init); echo "$OUT"; B=$(echo "$OUT" | sed -n 's/^base: \([0-9a-f]*\).*/\1/p'); git -C ~/projects/simplex_mind cat-file -e "$B" && echo "BASE FROM BRAIN" || echo "FAIL base not in brain"
  ```
  **Pass:** three lines `scratch: /home/<you>/projects/simplex_mind/.work/SIMP-L1-999`, `checkout: /home/<you>/projects/simplex_mind`, `base: …`, then `BASE FROM BRAIN`. **Fail:** `checkout: /tmp/rp-check`, no `checkout:` line, or `FAIL base not in brain` (the old code took the base from the folder you ran it in).
  <!-- src: review_package.py main, checkout_for -->
  Expected, do not report: SIMP-L1-999 is a made-up ticket id; C5 removes its folder.

- [ ] C3. A worktree's `.work` folder counts as a scratch folder (F2).
  ```bash
  cd ~/projects/simplex_mind && git worktree add -q --detach ../rp-wt HEAD && python -c "import sys; sys.path.insert(0, 'src/utils/agent_skills'); import review_package as r; print([str(p) for p in r.work_roots()])" | grep -c "rp-wt/.work"; git worktree remove ../rp-wt
  ```
  **Pass:** `1`. **Fail:** `0` (the old code listed only the main checkout's `.work`).
  <!-- src: review_package.py work_roots, _worktrees -->

- [ ] C4. The skill tells the orchestrator to check the `checkout:` line (F3).
  ```bash
  cd ~/projects/simplex_mind && grep -c "checkout:" .claude/skills/delegated-work/SKILL.md
  ```
  **Pass:** `2` (step 1, Base, and step 5, Review). **Fail:** `0` or `1`.

- [ ] C5. Clean up what C2 made.
  ```bash
  rm -rf ~/projects/simplex_mind/.work/SIMP-L1-999 /tmp/rp-check && ls ~/projects/simplex_mind/.work | grep -c SIMP-L1-999
  ```
  **Pass:** `0`.

## Dev-command appendix

- `python -m pytest <files>`: runs tests; free.
- `simplex review-package --ticket <ID> --init --repo <dir>`: makes the ticket's paper folder and prints the base commit; free, writes only inside `.work/`.
- `simplex review-package ... --base ... --head ... --out <file>`: writes a review diff; free.
- `git worktree add/remove`: makes and removes a second working folder of the repo; free, local only.
- `git pull`: fetches develop from GitHub; free.
- `npx jest --listTests`, `npx tsc --listFilesOnly`: list what the tools would read; free, run nothing.
- `git check-ignore -v <path>`: shows which ignore line covers a path; free.
- Nothing in this checklist pushes or calls a model.

## Known limits

- The fix in section C is on `develop` only; `app_test2` gets it only when develop is merged into it (you decide).
- A guarded write lists the worktrees of every registered project (one git call each, at most 5 s); with many projects that adds a little time to each subagent write.
- `master` of simplex_mind still names `~/.simplex-work` (your instruction: master left as it is).
- The settings allow reading and editing without a prompt under `~/projects/**/.work/` only; a project kept elsewhere is asked about once per path.
- The running bundler picks up the Metro change at its next start.
- Ticket notes written before today still name `~/.simplex-work/...` paths; those papers are now under `~/projects/app_test2/.work/` (Shop Smart) and `~/projects/simplex_mind/.work/` (brain tickets).
- Nothing cleans `.work/`; delete a ticket's folder by hand when its work is done.
- A project that has no `.work/` line in its `.gitignore` gets the refusal of A5 until the line is added (only app_test2 and the brain have it today).
