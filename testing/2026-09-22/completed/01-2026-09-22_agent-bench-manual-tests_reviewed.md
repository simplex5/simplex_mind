# simplex bench — sandboxed subagent benchmark — manual tests (SIMP-D2-126)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-22_agent-bench-manual-tests_reviewed.md`. Ticket SIMP-D2-126 closes only on your marks.

**What changed:** a new command, `simplex bench`, runs one subagent (for now the scribe)
under different model/effort settings against five fixed bookkeeping tasks. It scores each
run automatically and writes a report with scores, cost and time. Every run happens in a
throwaway copy of the brain, in your temp folder, with its own empty databases, so your real
tickets and memory are never touched. Sections A and C cost nothing. Section B makes ONE real
model call (about $0.20).

**Verified against:** 8bf6c30f566622a15ada433e7234f32886b6183b. Re-stamped 2026-09-27 (SIMP-D2-134): the free steps (prerequisites, A1–A6, C1) were re-run from this file's own bytes on develop and printed exactly the Pass lines below; agent_bench.py is unchanged since 0cf0d33 (the only later change in the covered paths is two unrelated `simplex subconscious` entries in cli.py), so B1/B2 rest on the 0cf0d33 evidence below and were not re-spent.
Original stamp: b319556.
**Re-stamped 0cf0d33 2026-09-22 after the suite was rebuilt on real delegation shapes.** A1's
task list, A2's sample line, A3's source note and C1's count were updated. Every free step (A2–A6,
C1) was re-run as written from the develop worktree, with `simplex` dispatched to that tree:
A2 `5`, A3 `sandbox 8` / `real 0`, A4 both lines, A5 and A6 `refused exit=2`, C1 `36 passed`.
B1 matches the $0.20 run the session made before the rebuild (score 100%); T1 is a different
task now, and the full 30-run matrix scored it 100% on every Opus 5.5 low run. B2's extraction
was run against a real report (`1`).
**Covers:** src/utils/agent_skills/agent_bench.py,src/simplex_cli/cli.py,tests/test_agent_bench.py
**Branch under test:** develop. This check is only valid on a checkout that carries the code:
a different branch runs different code, and `animal-town` does not have the command until it
is merged.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ x] Switch to develop. Switching branches also switches which code runs:
      ```
      git checkout develop && git branch --show-current
      ```
      Pass: the last line is `develop`.
      Fail: `error: Your local changes … would be overwritten`. Commit or stash them on
      animal-town first.
- [ ] The bench commit is present:
      ```
      git log --oneline -1 -- src/utils/agent_skills/agent_bench.py
      ```
      Pass: a line starting `b319556` (or a later sha) containing `SIMP-D2-126`.
      Fail: no output (develop does not carry the tool).
      evidence: 
      <user>@<host> MINGW64 /h/projects/simplex_mind (develop)
      $ git log --oneline -1 -- src/utils/agent_skills/agent_bench.py
      0cf0d33 improvement: simplex bench scribe suite rebuilt on real delegation shapes (duplicate checks, closure-guard parking, two-tier checklist from evidence, multi-file corrections); token columns in the report (SIMP-D2-126)
      (venv)

---

## A. Model-free modes (cost: nothing)

- [ x] **A1. The command exists and lists the scribe tasks.**
      ```
      simplex bench --list-tasks
      ```
      Pass: exactly these five lines:
      ```
      T1  review findings -> tickets (duplicate check, split-from)
      T2  park tickets + systems.md
      T3  record results: notes + memory (scope, supersede)
      T4  author a two-tier checklist from verifier evidence
      T5  apply dry-run corrections to two checklists
      ```
      <!-- src: agent_bench.py main --list-tasks; SUITES["scribe"] -->
      Fail: `ERROR unknown command: bench --list-tasks` followed by the usage list. You are not
      on develop, or the venv is not active.
      <!-- src: simplex_cli/cli.py main — unknown-command branch (observed on animal-town) -->

- [ x] **A2. The self-test: every check can fail and can pass.** For each task it grades an
      untouched sandbox (every "task done" check must FAIL) and a correct solution (every check
      must PASS). It runs the sandbox's own copies of the ticket and memory tools, which takes
      about 15 s.
      ```
      simplex bench --self-test > database/bench-selftest.txt; grep -c '^OK T' database/bench-selftest.txt
      ```
      Pass: `5`. `cat database/bench-selftest.txt` shows lines like
      `OK T1 review findings -> tickets (duplicate check, split-from): baseline outcome checks passing=none; golden failures=none`, ending with
      `sandboxes: C:\Users\<user>\Temp\simplex-bench\<stamp>`.
      <!-- src: agent_bench.py self_test; main prints "sandboxes: {out}" -->
      Fail: anything under 5. Paste the file. A `FAIL T…` line names the check that misbehaved.

- [x ] **A3. The sandbox got the writes, and your real database did not.** The first command
      reads the ticket DB of the sandbox A2 built (6 seeded tickets + 2 from the T1 correct
      solution). The second reads your real brain DB for the fixture's `BNCH` prefix.
      ```
      OUT=$(sed -n 's/^sandboxes: //p' database/bench-selftest.txt); echo "OUT=$OUT"; python -c "import sqlite3,sys; print('sandbox', sqlite3.connect(sys.argv[1] + '/T1-golden/benchtown/database/tickets.db').execute('select count(*) from tickets').fetchone()[0])" "$OUT"; python -c "import sqlite3; print('real', sqlite3.connect('database/tickets.db').execute(\"select count(*) from tickets where id like 'BNCH%'\").fetchone()[0])"
      ```
      Pass: `sandbox 8` and `real 0`.
      <!-- src: agent_bench.py build_template (seeds BNCH-B1-001..006), _t1_golden (creates 2) -->
      Fail: `sandbox` is not 8 (the self-test did not build its sandbox), or `real` is above 0
      (a leak: stop and report it).

- [x] **A4. Dry run prints the plan and spends nothing.**
      ```
      simplex bench --dry-run --config claude-opus-5-5:low --config claude-sonnet-5:xhigh | grep -E '^agent |^DRY RUN'
      ```
      Pass: two lines. The first starts `agent scribe; configs ['claude-opus-5-5:low', 'claude-sonnet-5:xhigh']; tasks ['T1', 'T2', 'T3', 'T4', 'T5']; reps 3 -> 30 runs`.
      The second starts `DRY RUN — no model calls.`
      <!-- src: agent_bench.py main — plan print and dry-run exit -->
      Fail: no `DRY RUN` line.

- [x ] **A5. A malformed config is refused.**
      ```
      simplex bench --config claude-opus-5-5 || echo "refused exit=$?"
      ```
      Pass: `ERROR --config must be MODEL:EFFORT, got 'claude-opus-5-5'` then `refused exit=2`.
      <!-- src: agent_bench.py main config validation -->
      Fail: it prints `building sandbox template`.

- [x ] **A6. An output folder inside the brain is refused.** A sandbox nested in the real repo
      would pick up the real CLAUDE.md and git repo, so the tool refuses it before creating anything.
      ```
      simplex bench --dry-run --out database/bench-inside || echo "refused exit=$?"; ls database/bench-inside
      ```
      Pass: `ERROR --out database\bench-inside is inside the brain checkout; …`, then
      `refused exit=2`, then `ls: cannot access 'database/bench-inside': No such file or directory`.
      <!-- src: agent_bench.py main — _under(out, brain roots) check before out.mkdir -->
      Fail: it prints `building sandbox template`, or the `ls` lists a folder.

## B. One real run (SPENDS about $0.20, capped at $1)

- [x ] **B1. One scribe task on Opus 5.5 low.** It takes 10–90 s.
      ```
      simplex bench --config claude-opus-5-5:low --tasks T1 --reps 1 --budget-usd 1 --total-budget-usd 1 | tee database/bench-smoke.txt | grep -E '^leak guard|^  score|^report:'
      ```
      Pass: three lines. `leak guard watching N real DBs`, with N above 0 (it counts your real
      memory.db plus every project's tickets.db). Then a line like `  score 100%  $0.201  11.5s`.
      Then `report: C:\Users\<user>\simplex-bench\<stamp>\report.md  total spend $0.20`.
      <!-- src: agent_bench.py main — leak-guard print, per-run print, final report line -->
      Fail: `ERROR leak guard has nothing to watch`, `ERROR claude CLI not found on PATH`, an
      `ERROR … model not honoured` or `agent not honoured` suffix, or a `LEAK` line.
      **Expected — do not report:** a score under 100%. The bench measures the model, so a
      failed check is a finding about the model, not a tool bug. Paste the report's
      `## Failed checks` section instead.
      evidence: 
      <user>@<host> MINGW64 /h/projects/simplex_mind (develop)
      $ simplex bench --config claude-opus-5-5:low --tasks T1 --reps 1 --budget-usd 1 --total-budget-usd 1 | tee database/bench-smoke.txt | grep -E '^leak guard|^  score|^report:'
      leak guard watching 6 real DBs
      score 100%  $0.291  16.5s  ERROR agent not honoured: loaded tools ['Edit', 'Glob', 'Grep', 'PowerShell', 'Read', 'Write'], scribe.md declares ['Bash', 'Edit', 'Glob', 'Grep', 'PowerShell', 'Read', 'Write']
      report: C:\Users\<user>\AppData\Local\Temp\simplex-bench\20260928T023241Z\report.md  total spend $0.29
      (venv)

- [x ] **B2. The report exists and names the config.**
      ```
      R=$(sed -n 's/^report: \(.*report\.md\).*/\1/p' database/bench-smoke.txt); echo "R=$R"; grep -c '^| claude-opus-5-5:low | 1 |' "$R"
      ```
      Pass: `1`.
      <!-- src: agent_bench.py _report summary row -->
      Fail: `0` or `No such file`.

## C. Tests

- [x ] **C1.** Run the bench tests:
      ```
      python -m pytest tests/test_agent_bench.py
      ```
      Pass: the last line starts `36 passed in`.
      Fail: any `failed` count.

- [ x] **Return to your working branch — only if the prerequisites switched you away from `animal-town`** (if you were already on develop, tick this box and skip the command):
      ```
      git checkout animal-town && git branch --show-current
      ```
      Pass: `animal-town`.

## Known limits

- Only a scribe task suite exists. Other agents (implementer, verifier) would need
  Unity-backed tasks and are not covered.
- The effort level cannot be observed: the stream-json output names neither the agent nor the
  effort. The agent is confirmed by its exact tool grant, and the effort is trusted from
  `--effort`, with the parent session's `CLAUDE_EFFORT` stripped so it cannot override it.
- The leak guard fingerprints table contents. Reads in another Claude session do not trip it.
  Writes do: a ticket or memory written during a matrix stops it with `LEAK`, which is a false
  alarm in that case.
- The bench tests the agent definition on the branch you run it from. Run it from
  `animal-town` (after the merge) to test that branch's scribe.

## Dev commands used

- `simplex bench --list-tasks`: lists the suite's tasks. Free.
- `simplex bench --self-test`: proves every check fails on the untouched sandbox and passes
  on a correct solution. Free, no model call.
- `simplex bench --dry-run --config M:E`: builds one sandbox and prints the plan. Free.
- `simplex bench --config M:E [--tasks …] [--reps N] [--budget-usd X] [--total-budget-usd Y] [--out DIR]`:
  **spends money**, one `claude -p` call per task × rep × config.
- `python -m pytest tests/test_agent_bench.py`: the tool's tests. Free.
- `git checkout develop` / `git checkout animal-town`: branch switch.
