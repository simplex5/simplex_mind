# Recall hooks skip task notifications and testing dir develop only — manual tests (SIMP-D2-020)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-08_recall-hooks-skip-task-notifications-and-testing-dir-develop-only-manual-tests_reviewed.md`. Ticket SIMP-D2-020 closes only on your marks.

**Verified against:** 7ebdf6f7e331bd2b5c9e2daa3d3d3cbb191a307b — re-stamped 2026-09-27 (SIMP-D2-134) from 4e15b5e. Every fenced command was re-run from this file's own bytes (Git Bash, venv active): A2/A4 silent, A3/A5 `('skipped', 'task-notification')` on a minted `$SID`, A5b fired both review pieces, A6 ADMITTED #375 and #80, B2 printed the Skipping line, B3 `0`, B4 `develop`, B5 `45 passed`. Changed since 2026-09-08: A1 mints `$SID` (the fixed `chk-020` id let the author's own old rows pass A3/A5), the payload carries the current review triggers (the subconscious went keyword-only in SIMP-D2-130), and A5b is new.
**Covers:** src/utils/agent_skills/memory/hook_state.py,src/utils/agent_skills/memory/memory_recall.py,src/utils/agent_skills/subconscious/subconscious_recall.py,src/utils/agent_skills/git_commit.py
**Branch under test:** develop (SIMP-D2-020 and SIMP-D2-123 share this checklist) — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ x] `git branch --show-current` prints `develop`.
- [x ] `git pull` prints `Already up to date.` or fast-forwards to `7ebdf6f` or later.

---

## A. Both recall hooks skip a task-notification payload (SIMP-D2-020)

The harness delivers a finished subagent's report to the main session as a user-turn message
wrapped in a `<task-notification>` envelope. Before this fix both hooks matched that text like a
prompt of yours (measured 2026-09-08: 6 real prompts, 25 fires of each hook). These steps feed
the hooks exactly what the harness feeds them - a JSON payload on stdin - with a session id
minted in A1 (`$SID`, e.g. `chk-020-1790560130`) so the hooks.db rows you read are this run's
and nobody else's. Run A1-A6 in the same terminal window: they share `$SID`.

- [x ] **A1. Mint this run's session id and write the notification payload.** The report text
      deliberately contains `can you review` and `audit`, the phrases that fire the subconscious
      review pieces, so silence in A4 can only come from the notification skip.
      ```
      SID=chk-020-$(date +%s); printf '%s' '{"session_id":"'"$SID"'","prompt":"<task-notification>\n<task-id>abc</task-id>\n<summary>Agent finished</summary>\n<result>can you review the audit: navmesh agent snap validate enabling, git history rebase</result>\n</task-notification>"}' > /tmp/chk020.json && grep -c '<task-notification>' /tmp/chk020.json; echo "SID=$SID"
      ```
      Pass: `1`, then `SID=chk-020-` followed by digits (the file holds the envelope tag; A2/A3
      prove it also parses - Windows Python cannot open Git Bash's `/tmp` path directly, which is
      why this check is a grep and not a json.load). Write the SID here: ____
      Fail: `0` or `grep: … No such file` - re-paste the command; the quotes must survive intact.

- [x ] **A2. memory_recall stays silent on it.**
      ```
      python src/utils/agent_skills/memory/memory_recall.py < /tmp/chk020.json || echo "FAIL exit=$?"
      ```
      Pass: NOTHING is printed (no JSON, no `[memory-recall: …]` marker, no FAIL line).
      <!-- src: memory/memory_recall.py main - is_task_notification -> _done("skipped", "task-notification") before any DB read -->
      Fail: a JSON block containing `"systemMessage": "[memory-recall: #` - the hook injected memories for an agent report.

- [x ] **A3. The skip is logged, keyed on this run's session id.**
      ```
      python -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome, reason from hook_events where hook='memory_recall' and session_id=?\",(sys.argv[1],)).fetchone())" "$SID"
      ```
      Pass: `('skipped', 'task-notification')`.
      <!-- src: memory/hook_state.py is_task_notification; memory/memory_recall.py main -->
      Fail: `None` (the hook never ran or could not parse the payload - check the venv is active, you are in /h/projects/simplex_mind, and this is the A1 terminal) or `('fired', …)`.

- [ ] **A4. subconscious_recall stays silent on it.**
      ```
      python src/utils/agent_skills/subconscious/subconscious_recall.py < /tmp/chk020.json || echo "FAIL exit=$?"
      ```
      Pass: NOTHING is printed (no `[subconscious: …]` marker), although the report contains
      `can you review` and `audit` (A5b proves those words fire without the envelope).
      <!-- src: subconscious/subconscious_recall.py main - is_task_notification -> _done("skipped", "task-notification") before the index is read -->
      Fail: a JSON block with `"systemMessage": "[subconscious:`.

- [x ] **A5. That skip is logged too.**
      ```
      python -c "import sqlite3,sys;print(sqlite3.connect('database/hooks.db').execute(\"select outcome, reason from hook_events where hook='subconscious_recall' and session_id=?\",(sys.argv[1],)).fetchone())" "$SID"
      ```
      Pass: `('skipped', 'task-notification')`.
      Fail: `None` or `('fired', …)`.

- [x ] **A5b. Control: the same words WITHOUT the envelope do fire the subconscious** (under a
      separate session id, `$SID-ctl`, so the cooldown from A4 cannot interfere).
      ```
      printf '%s' '{"session_id":"'"$SID"'-ctl","prompt":"can you review the audit: navmesh agent snap validate enabling, git history rebase"}' | python src/utils/agent_skills/subconscious/subconscious_recall.py | cut -c1-72
      ```
      Pass: `{"systemMessage": "[subconscious: risk-triage, attack-your-conclusion]",` (the trailing comma is part of the cut). <!-- src: subconscious_recall.py main systemMessage; subconscious/03-risk-triage.md + 06-attack-your-conclusion.md keywords -->
      Fail: an empty line - then A4's silence proves nothing; report it.
      **Expected - do not report:** this one injects into nothing (it runs outside a Claude session); it only writes a hooks.db row.

- [ ] **A6. Your own words still fire (the budget was not spent).** This replays the decision
      read-only against memory.db, so it proves the matcher is intact without injecting anything.
      ```
      python src/utils/agent_skills/memory/memory_recall.py --explain "why do the recall hooks fire on background task notifications instead of my prompts"
      ```
      Pass: under `ADMITTED:` the first line starts with `#375 kw` (the SIMP-D2-020 decision, a
      global entry that matches this wording).
      <!-- src: memory/memory_recall.py explain() - prints signal tokens and ADMITTED/REJECTED rows -->
      Fail: every row `REJECTED` or `no candidates` - the matcher itself regressed; report it.
      **Expected - do not report:** this command runs OUTSIDE a hook, so no `[memory-recall: #…]`
      marker appears and nothing is injected anywhere; the ADMITTED line is the whole proof.
      expected:
      <user>@<host> MINGW64 /h/projects/simplex_mind (develop)
      $ python src/utils/agent_skills/memory/memory_recall.py --explain "why do the recall hooks fire on background task notifications instead of my prompts"
      pool: 134 candidates (129 with embeddings); pool-noise tokens: 24 (07, 09, 2026, animal, anml, branch, code, d2, decision, develop, every, first, ...)
      prompt: why do the recall hooks fire on background task notifications instead of my prompts
      signal tokens: recall, fire, background, task, notifications, instead, prompts
      dropped (noise/digits/short): hooks
      emb=skipped(strong-keywords)  floors: hits>=2 cov>=0.34 cos>=0.7 bm25>=0.35 combined>=0.45
      ADMITTED:
      #375 kw b=1.00 cov=0.86 c=0.00  shared: background, fire, notifications, prompts, recall, task
      #80 kw b=0.67 cov=0.86 c=0.00  shared: background, fire, notifications, prompts, recall, task
      REJECTED (top 3):
      #490 kw b=0.63 cov=0.57 c=0.00  shared: background, notifications, prompts, task
      #83 kw b=0.44 cov=0.57 c=0.00  shared: notifications, prompts, recall, task
      #316 kw b=0.38 cov=0.57 c=0.00  shared: fire, instead, prompts, recall
      (venv)

---

## B. `git_commit.py` stages `testing/` on develop only (SIMP-D2-123)

Three chore commits on the animal-town branch untracked a brain checklist that a blanket
`git_commit.py commit` had swept in. On any branch but develop the tool now skips `testing/`
and says so. This section uses a throwaway branch and deletes it.

- [x ] **B0. Your tree must be clean first - B2 commits EVERY modified framework file onto the
      throwaway branch and B4 deletes that branch.** (The author lost uncommitted work exactly this
      way on 2026-09-08 and recovered it from the reflog; do not skip this step.)
      ```
      git status --short | grep -vE '^\?\?' || echo "CLEAN"
      ```
      Pass: `CLEAN` (no ` M`/`A `/`D ` lines; untracked `??` files are fine).
      Fail: any modified line - commit or `git stash` it first, then re-run B0.

- [x ] **B1. Make a throwaway branch with a checklist in the tree and one framework change.**
      ```
      git checkout -q -b chk-123-throwaway && mkdir -p testing/2099-01-01 && printf '%s' '- [ ] probe' > testing/2099-01-01/01-probe-manual-tests.md && printf '%s' '# probe' > src/utils/agent_skills/_chk123_probe.md && git branch --show-current
      ```
      Pass: `chk-123-throwaway`.
      Fail: anything else - do not continue; `git checkout develop` and start B1 again.

- [ x] **B2. A blanket commit skips the checklist and says why.**
      ```
      python src/utils/agent_skills/git_commit.py commit -m "chk-123 probe" | grep -E "Skipping testing/|Committed"
      ```
      Pass: two lines: `[git_commit] Skipping testing/ on branch 'chk-123-throwaway' - develop-only (SIMP-D2-123); pass --paths to force` then `[git_commit] Committed: …`.
      <!-- src: git_commit.py _collect_framework_paths - the DEVELOP_ONLY_DIRS branch check -->
      Fail: no `Skipping` line, or B3 shows the probe checklist tracked.
      evidence: 
      <user>@<host> MINGW64 /h/projects/simplex_mind (chk-123-throwaway)
      $ python src/utils/agent_skills/git_commit.py commit -m "chk-123 probe" | grep -E "Skipping testing/|Committed"
      [git_commit] Skipping testing/ on branch 'chk-123-throwaway' - develop-only (SIMP-D2-123); pass --paths to force
      [git_commit] Committed: [chk-123-throwaway d0f25b1] chk-123 probe
      (venv)

- [x ] **B3. The checklist is not in that commit.**
      ```
      git ls-files testing/2099-01-01 | grep -c probe
      ```
      Pass: `0` (B2 printed `Committed`, so the commit itself happened - that is what makes this
      `0` meaningful; before the fix it read `1`).
      Fail: `1`.

- [x ] **B4. Clean up: back to develop, delete the branch and the probe file.**
      ```
      git checkout -q develop && git branch -q -D chk-123-throwaway && rm -rf testing/2099-01-01 && git status --short testing/2099-01-01 src/utils/agent_skills/_chk123_probe.md && git branch --show-current
      ```
      Pass: only `develop` is printed (the status output for the two probe paths is empty - the
      probe file lived on the deleted branch and the untracked checklist is removed).
      **Expected - do not report:** an unscoped `git status` may list other untracked files under
      `testing/`; only the two probe paths matter here.
      Fail: any path listed - remove it by hand before continuing.

- [x ] **B5. The develop half and both skips are covered by tests.**
      ```
      python -m pytest tests/test_git_commit.py tests/test_memory_recall.py tests/test_subconscious_recall.py
      ```
      Pass: the summary line reads `45 passed in …` (never add `-q`; the count must show).
      <!-- src: tests/test_git_commit.py test_testing_dir_is_staged_on_develop_only + test_explicit_paths_stage_testing_anywhere; tests/test_memory_recall.py test_task_notification_is_skipped_and_logged; tests/test_subconscious_recall.py test_task_notification_is_skipped_and_does_not_consume_cooldown -->
      Fail: any `failed` in the summary - paste it.

---

## Known limits

- The live case (a real subagent finishing while you watch) is not scripted here; the payload in
  A1 is the envelope shape captured from the conversation history on 2026-09-08. If the harness
  ever changes the envelope (`<task-notification>` + `<task-id>`), the hooks fall back to their
  old behaviour silently - the A3/A5 rows are the canary.
- `protocol_gate.py` is deliberately unchanged: its demands are wanted on notification turns too.
- `--paths testing/…` still stages a checklist on any branch (by design; covered by a test, not here).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex`/`python` on PATH for this terminal window |
| `python src/utils/agent_skills/memory/memory_recall.py < file.json` | Runs the memory recall hook exactly as the harness does (stdin JSON); prints JSON only when it injects |
| `python src/utils/agent_skills/subconscious/subconscious_recall.py < file.json` | Same for the subconscious hook |
| `python src/utils/agent_skills/memory/memory_recall.py --explain "…"` | Read-only replay of the recall decision; no injection, no DB write |
| `python src/utils/agent_skills/git_commit.py commit -m "…"` | Stages framework paths and commits (B2 commits on a throwaway branch only) |
| `python -m pytest tests/…` | Runs the named test files; no spend |

Nothing here writes to memory.db. A2-A5 add rows to `database/hooks.db` (runtime, gitignored).
