# Memory tree filing is automatic (SIMP-D1-147)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-22_memory-tree-auto-filing-manual-tests_reviewed.md`. Ticket SIMP-D1-147 closes only on your marks.

Your decision (2026-10-21): filing memories into the tree is the system's job, never a step for you or an agent. Now:
- every memory written on a built tree is filed at once (`FILED under <path> (auto, …)`), also those approved from the
  distiller;
- the weekly memory sweep runs the tree upkeep: it files leftovers, grows new groups out of `unsorted`, and builds a
  machine's first tree on its own once `memory_tree.TREE_BUILD_READY` is switched on (by the commit that adopts the
  recall battery's chosen settings; until then this machine's tree stays unbuilt and recall works as before);
- doctor reports the tree's state instead of handing you a procedure.
Section B looks at your own brain (nothing is written). Section C switches the build on in a throwaway copy of the brain
and watches it build and file; section D removes the copy.

**Verified against:** 52ddb2eb5ebe8b0449071619ce2ed7f6d0521b65
**Covers:** src/utils/agent_skills/memory/memory_tree.py, src/utils/agent_skills/memory/memory_write.py, src/utils/agent_skills/memory/memory_tree_backfill.py, src/utils/agent_skills/memory/memory_sweep.py, src/utils/agent_skills/memory/memory_tree_cli.py, src/utils/agent_skills/memory/distiller.py, src/utils/agent_skills/doctor.py, scripts/bootstrap.sh
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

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
      [agent] For you: your own terminal; the agent ran every command through venv/bin.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `52ddb2e` or later.

      **Seen:**
      ```
      [agent] PASS: develop is pushed at 650a1a5 (later than 52ddb2e).
      ```

---

## A. The tests

- [x] **A1. The tests of this change pass.**
      ```
      venv/bin/python -m pytest -n auto tests/test_memory_tree.py tests/test_memory_write.py tests/test_memory_tree_backfill.py tests/test_memory_sweep.py tests/test_doctor.py tests/test_distiller.py
      ```
      Pass: the last line reads `360 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.

      **Seen:**
      ```
      [agent] PASS: 360 passed in 17.58s.
      ```

## B. On your brain (read-only)

- [x] **B1. Doctor says what the tree waits for, with no procedure for you.**
      ```
      simplex doctor | grep "memory tree"
      ```
      Pass: `[ OK ] memory tree: not built yet: waits for the recall settings (SIMP-D1-098, SIMP-D1-092); the weekly
      memory sweep builds it after`. <!-- src: doctor.py check_memory_tree -->
      Fail: a `[WARN]` line, or a line telling you to run `draft` and review a file (the old text).

      **Seen:**
      ```
      [agent] PASS on your brain: [ OK ] memory tree: not built yet: waits for the recall settings (SIMP-D1-098, SIMP-D1-092); the weekly memory sweep builds it after
      ```

- [x] **B2. The upkeep, as a dry run, would build nothing yet.**
      ```
      simplex memory tree maintain --dry-run
      ```
      Pass: `OK not built: 443 active memories; the first build waits for the recall settings (SIMP-D1-098, SIMP-D1-092)
      (dry run, nothing written)` (the count is your number of active memories; 443 when this was written).
      <!-- src: memory_tree_backfill.py _maintain_summary, WAITING_REASON; memory_tree_cli.py maintain -->
      Fail: `ERROR` or any `built` line.

      **Seen:**
      ```
      [agent] PASS on your brain: OK not built: 443 active memories; the first build waits for the recall settings (SIMP-D1-098, SIMP-D1-092) (dry run, nothing written)
      ```

- [x] **B3. The weekly memory sweep runs the upkeep.**
      ```
      venv/bin/python src/utils/agent_skills/memory/memory_sweep.py --dry-run | grep "^TREE"
      ```
      Pass: `TREE not built: 443 active memories; the first build waits for the recall settings (SIMP-D1-098,
      SIMP-D1-092) (dry run, nothing written)`. <!-- src: memory_sweep.py run, TREE line -->
      Fail: no `TREE` line.
      **Expected, do not report:** without the grep the sweep also prints its usual `QUEUE …` retire candidates; a dry
      run writes none of them.

      **Seen:**
      ```
      [agent] PASS on your brain: TREE not built: 443 active memories; the first build waits for the recall settings (SIMP-D1-098, SIMP-D1-092) (dry run, nothing written)
      ```

## C. In a throwaway copy of the brain, with the build switched on

Each command starts by loading the copy's settings, so it runs against the copy, never your brain.

- [x] **C1. Make the copy, switch the build on there, run the upkeep: it builds the whole tree.**
      ```
      cd /home/simplex/projects/simplex_mind && .claude/skills/checklist-pass/make_brain_sandbox.sh 8 /home/simplex/projects/simplex_mind/.work/SIMP-D1-147/usersb && source .work/SIMP-D1-147/usersb/sb8/env.sh && sed -i 's/^TREE_BUILD_READY = False/TREE_BUILD_READY = True/' src/utils/agent_skills/memory/memory_tree.py && simplex memory tree maintain
      ```
      Pass: `sandbox 8 ready: …`, then `OK built N node(s), A of A active memories placed (backup …); filed 0; grew 0
      node(s), moved 0 from unsorted` (73 nodes and 443 memories when this was written; both numbers of A match).
      Fail: `ERROR`, `waiting`, or fewer placed than active.
      **Expected, do not report:** node names are made from each group's two most telling words, so some read oddly
      (`testing-speed`); they are labels for the tree, not titles.

      **Seen:**
      ```
      [agent] PASS in the copy: sandbox 8 ready; OK built 73 node(s), 443 of 443 active memories placed (backup .../usersb/sb8/brain/database/backups/20261022-072845Z); filed 0; grew 0 node(s), moved 0 from unsorted
      ```

- [x] **C2. A memory written in the copy is filed under a group at once.**
      ```
      source /home/simplex/projects/simplex_mind/.work/SIMP-D1-147/usersb/sb8/env.sh && python src/utils/agent_skills/memory/memory_write.py --scope global --type fact --importance 3 --content "The recall scoring battery compares RecallConfig variants on a memory.db snapshot copy with labelled cases."
      ```
      Pass: `FILED under global/<a group> (auto, 0.xx)` with a score of 0.60 or more, then `OK Memory entry created with
      ID …`. <!-- src: memory_write.py file_entry -->
      Fail: no `FILED` line, or a `SUGGEST --path` line (the old behaviour).

      **Seen:**
      ```
      [agent] PASS in the copy: FILED under global/testing-speed (auto, 0.69); OK Memory entry created with ID 502
      ```

- [x] **C3. A memory no group fits goes to unsorted.**
      ```
      source /home/simplex/projects/simplex_mind/.work/SIMP-D1-147/usersb/sb8/env.sh && python src/utils/agent_skills/memory/memory_write.py --scope global --type fact --importance 3 --content "Zebra quilt harmonica lighthouse marmalade."
      ```
      Pass: `FILED under global/unsorted (auto, no group scored 0.60 or more)`, then `OK Memory entry created with ID …`.
      Fail: no `FILED` line.

      **Seen:**
      ```
      [agent] PASS in the copy: FILED under global/unsorted (auto, no group scored 0.60 or more); OK Memory entry created with ID 503
      ```

- [x] **C4. Doctor in the copy reports the built tree with every memory placed.**
      ```
      source /home/simplex/projects/simplex_mind/.work/SIMP-D1-147/usersb/sb8/env.sh && simplex doctor | grep "memory tree"
      ```
      Pass: `[ OK ] memory tree: N node(s), P of P active memories placed, U in unsorted, last upkeep <today's date>`
      (both P equal). Fail: `[WARN]`, or the two P differ.
      **Expected, do not report:** doctor in the copy prints other WARN and FAIL lines (`simplex_dashboard`): the copy
      cuts the dashboard off on purpose; it may also print a `no transcript directory resolves for the simplex_mind repo
      (…/usersb/sb8/brain)` line above the grep's result, since no Claude Code session ever ran in the copy's folder.

      **Seen:**
      ```
      [agent] PASS in the copy: [ OK ] memory tree: 73 node(s), 445 of 445 active memories placed, 55 in unsorted, last upkeep 2026-10-22 (plus the expected no-transcript-directory line)
      ```

- [x] **C5. The next upkeep finds nothing left to file.**
      ```
      source /home/simplex/projects/simplex_mind/.work/SIMP-D1-147/usersb/sb8/env.sh && simplex memory tree maintain
      ```
      Pass: `OK filed 0; grew 0 node(s), moved 0 from unsorted` (C2 and C3 were filed when written).
      Fail: `filed` with a number above 0, or `ERROR`.

      **Seen:**
      ```
      [agent] PASS in the copy: OK filed 0; grew 0 node(s), moved 0 from unsorted
      ```

## D. Remove the copy

- [x] **D1. Delete the copy and close that terminal** (run it even if this box already shows a mark).
      ```
      cd /home/simplex/projects/simplex_mind && rm -rf .work/SIMP-D1-147/usersb && ls .work/SIMP-D1-147/usersb 2>&1 | head -1
      ```
      Pass: `ls: cannot access '.work/SIMP-D1-147/usersb': No such file or directory`. Then close this terminal: the
      copy's settings loaded in C stay in it until it closes.
      Fail: the folder is still listed.

      **Seen:**
      ```
      [agent] PASS: ls: cannot access '.work/SIMP-D1-147/usersb': No such file or directory. If you rerun section C yourself, run D1 again after it.
      ```

---

## Known limits

- Accepted limit (SIMP-D1-147 F1): two writes at the same instant in a scope with no unsorted group yet can leave one
  memory unfiled until the weekly upkeep files it.
- Accepted limit (SIMP-D1-147 F12): a corrupted (non-UTF-8) draft file stops an interrupted first build from starting
  over; doctor warns.
- Accepted limit (SIMP-D1-147 F17): passing an empty scope list to the filing functions widens the candidate nodes
  instead of narrowing them; no part of the system does that today.
- Accepted limit: an automatically filed memory is tagged like a chosen one (link source `write`): a new tag would need a
  memory.db table rebuild on every machine (ruling R1, memory #500).
- Not covered live: `simplex distill --approve` printing `FILED #<id> under <path>`, because this machine has no pending
  distiller candidate; `tests/test_distiller.py` (in A1) covers it. Memories written by `memory_db.py add` and
  `memory_post_run.py` are filed by the weekly upkeep, not at write time.
- Not covered: the Windows scheduled task and the cron line themselves; the upkeep rides inside the existing memory sweep
  run, which they already start every Sunday at 04:30.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/bin/python -m pytest -n auto <files>` | Runs the named test files in parallel; no spend |
| `simplex doctor` | Health check; read-only |
| `simplex memory tree maintain [--dry-run]` | The tree upkeep now (the weekly sweep runs it); `--dry-run` writes nothing |
| `memory_sweep.py --dry-run` | The weekly memory sweep without writing anything |
| `.claude/skills/checklist-pass/make_brain_sandbox.sh 8 <folder>` | Makes a throwaway copy of the brain (its databases copied) |
| `memory_write.py …` (in C) | Writes a memory into the copy only |

Nothing here writes to your brain; section C writes only into the copy, and D1 removes it.
