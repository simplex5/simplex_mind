# Addressed memory tree — manual tests (SIMP-D1-161)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-23_addressed-memory-tree-manual-tests_reviewed.md`. Ticket SIMP-D1-161 closes only on your marks.

What this proves: a second kind of memory tree (the **addressed tree**: each memory sits under
`scope/subject/ticket`, the way an IP address follows who owns it) can be built on a copy of memory.db,
and the recall benchmark (`<user> memory eval`) now measures it in the same run as `old`, `today` and the
meaning tree's `tree:V1`…`tree:V5` with the floor sweep. The paid benchmark run itself is SIMP-D1-162 and is
NOT part of this checklist: nothing here calls a model or spends money.

**Verified against:** 668a8bd95df93911792e420463efff7ade8d88c3
**Covers:** src/utils/agent_skills/memory/memory_tree_backfill.py, src/utils/agent_skills/memory/memory_tree_cli.py, src/utils/agent_skills/memory/memory_tree.py, src/utils/agent_skills/memory/recall_eval.py, src/utils/agent_skills/memory/recall_battery.py
**Branch under test:** feature/SIMP-D1-161-addressed-tree — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/<user>/projects/<user>_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/<user>/projects/<user>_mind
      source venv/bin/activate
      ```
      The steps below activate the venv themselves in their first line, so they also run after `!` inside a
      Claude session.
- [ ] `git branch --show-current` prints `feature/SIMP-D1-161-addressed-tree`.
- [ ] The no-tree and meaning-tree copies from the last benchmark exist (this machine, D1, only):
      ```
      ls /home/<user>/projects/<user>_mind/.work/SIMP-D1-155/confirm/notree.db /home/<user>/projects/<user>_mind/.work/SIMP-D1-155/confirm/tree.db
      ```
      Pass: both paths print. Fail: `No such file or directory`.

Every step below works in one folder of copies (`D`) and reads the last benchmark's copies (`S`). Each
step's command starts with the same first line, which goes to the repo, activates the venv and sets `D` and
`S`, so any step runs on its own in a fresh terminal window:
```
cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
```

---

## A. Build the addressed tree on a copy

- [ ] **A1. Make three copies from one snapshot** (no tree, meaning tree, and a no-tree copy to address).
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      rm -rf "${D:?}" && mkdir -p "$D" && python -c "import sqlite3; [sqlite3.connect('$S/'+a).backup(sqlite3.connect('$D/'+b)) for a, b in (('notree.db', 'notree.db'), ('tree.db', 'tree.db'), ('notree.db', 'addr.db'))]" && ls $D
      ```
      Pass: `addr.db  notree.db  tree.db`.
      Fail: a Python traceback (for example `sqlite3.OperationalError`). Paste it under this box.

- [ ] **A2. The live memory.db is refused.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory tree address --db database/memory/memory.db || echo "exit=$?"
      ```
      Pass: a line starting `ERROR` that contains `is the live memory database` and `use_db needs a copy`, then `exit=1`.
      <!-- src: memory_db.py use_db, memory_tree_cli.py _address/_fail -->
      Fail: an `OK addressed tree built` line (the live database was changed: tell me at once).

- [ ] **A3. Build the addressed tree on the copy.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory tree address --db $D/addr.db
      ```
      Pass: the first line reads `OK addressed tree built on …addr.db: 98 nodes, 226 memories under a ticket node, 100 under unsorted`,
      followed by one indented line per scope, among them `  global: 63 nodes, 183 memories (93 unsorted)`.
      <!-- src: memory_tree_cli.py _address -->
      Fail: an `ERROR` line, or a `WARN … link(s) refused` line. Paste it.
      Expected, do not report: a `WARN … ticket ids not found` line only means a memory names a ticket that no
      tickets.db holds; that memory still gets its own node.

- [ ] **A4. A copy that already holds a tree is refused** (address and meaning nodes never mix).
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory tree address --db $D/addr.db || echo "exit=$?"
      ```
      Pass: `ERROR …addr.db already holds a tree (98 node(s) below a scope root); start from a copy with no tree …`, then `exit=1`.
      <!-- src: memory_tree_backfill.py _build_addressed -->
      Fail: a second `OK addressed tree built` line.

- [ ] **A5. Look at the tree: does it group work the way you think of it?** Run A1 and A3 yourself first, even
      though they carry my marks: I ran them in a sandbox copy, so the copy is not on your machine yet.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory tree show global --db $D/addr.db | head -60
      ```
      Pass: node paths like `global/memory-tree/simp-d1-091` (a subject, then a ticket) and `global/cman-d1-019`
      (a ticket with no subject), each ticket node named by its ticket id in quotes (`"SIMP-D1-091"`), with its
      memory count. Expected, do not report: subject nodes show `0 memories`; their memories sit on the ticket
      nodes below them.
      This step is your judgement: write one line on whether these groups match how you think of the work
      (the meaning tree's groups did not, SIMP-D1-153).
      Fail: paths named after common words (`dashboard-tree`, …), which is the meaning tree, not this one.

## B. The benchmark runs every system side by side (no spend)

- [ ] **B1. Draw a small sample of real messages.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory eval sample --n 10 --seed 11 --out $D/sample.json
      ```
      Pass: `OK sample written to .work/SIMP-D1-161/check/sample.json: 10 messages (…)`.
      <!-- src: recall_eval.py cmd_sample -->
      Fail: an `ERROR` line.

- [ ] **B2. Pool with both trees: the meaning tree as before, the addressed tree named `addr`.** Takes about a minute.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory eval pool --sample $D/sample.json --db $D/notree.db --tree-db $D/tree.db --tree-db addr=$D/addr.db --sweep --out $D/pool.json 2>/dev/null
      ```
      Pass: `OK pool written to .work/SIMP-D1-161/check/pool.json: 10 messages, 113 systems, …`.
      <!-- src: recall_eval.py cmd_pool -->
      Fail: an `ERROR` line, or fewer systems.

- [ ] **B3. Every family is in the one pool.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      python -c "import json,collections; s=json.load(open('$D/pool.json'))['systems']; print(collections.Counter(x['name'].split(':')[0].split('@')[0] for x in s))"
      ```
      Pass: `Counter({'tree': 51, 'tree.addr': 51, 'today': 10, 'old': 1})`.
      Fail: `tree.addr` missing or smaller than `tree`.

- [ ] **B4. The free cost estimate for judging this pool.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory eval judge --pool $D/pool.json --model sonnet --effort medium --dry-run --out $D/judged.json
      ```
      Pass: a line starting `DRY RUN judge: 10 messages,` and ending `; no call made`, then `estimate:` lines.
      <!-- src: recall_eval.py _print_estimate -->
      Fail: anything that says a call was made, or a `spent` amount above $0.

- [ ] **B5. Bad `--tree-db` values are refused.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory eval pool --sample $D/sample.json --db $D/notree.db --tree-db $D/tree.db --tree-db $D/addr.db --out $D/x.json || echo "exit=$?"
      <user> memory eval pool --sample $D/sample.json --db $D/notree.db --tree-db $D/notree.db --out $D/y.json || echo "exit=$?"
      ```
      Pass: the first prints a usage line, then `error: --tree-db: at most one bare PATH; name the others NAME=PATH`
      and `exit=2`; the second prints an `ERROR` line ending `holds no memory tree; --tree-db is the copy with one`
      and `exit=1`.
      <!-- src: recall_eval.py tree_copies, cmd_pool -->
      Fail: an `OK pool written` line.

## C. The report page

- [ ] **C1. Render the page from FAKE ratings** (random 0/1/2, no model call), so the new rows can be seen.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      python .work/SIMP-D1-161/fake_judged.py $D/pool.json $D/judged-FAKE.json && <user> memory eval report --pool $D/pool.json --judged $D/judged-FAKE.json --out-dir $D/report --open
      ```
      Pass: `OK fake judgments written …`, then `OK report written to …: recall-eval.md, recall-comparison.html`, and the page opens.
      <!-- src: recall_eval.py cmd_report -->
      Fail: an `ERROR` line or a page that does not open.
      Expected, do not report: two `WARN no --tree-note for the copy of systems …` lines (a note is optional) and
      summary lines with random numbers.

- [ ] **C2. Look at the page.** Run A1, A3, B1, B2 and C1 yourself first, even though they carry my marks: I ran
      them in a sandbox copy, so the files are not on your machine yet. In the page C1 opened:
      - the tables list `tree.addr:V1` … `tree.addr:V5` beside `tree:V1` … `tree:V5`, `today` and `old`;
      - there is a **route recall** column, filled for `tree` and `tree.addr` rows and `–` for `today` and `old`;
      - the provenance lists both tree copies (`tree.db` for `tree:`, `addr.db` for `tree.addr:`);
      - there is a best setting for each tree family.
      Expected, do not report: every number is meaningless (the ratings are random). Only the layout is checked here.
      Fail: write what is missing.

- [ ] **C3. The last real benchmark still renders** (old pools keep working; no new spend).
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      <user> memory eval report --pool $S/pool.json --judged $S/judged-sonnet-medium.json --out-dir $D/report-old
      ```
      Pass: `OK report written to .work/SIMP-D1-161/check/report-old: recall-eval.md, recall-comparison.html`, then
      the same result as the last benchmark: a `best tree system by F1: tree:V3:` line with `needed-hit rate 0.49`.
      Expected, do not report: one `WARN no --tree-note given` line.
      Fail: an `ERROR` line or a Python traceback.

## D. Tests

- [ ] **D1. The focused tests pass.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      python -m pytest tests/test_memory_tree_addressed.py tests/test_recall_eval.py
      ```
      Pass: a last line `85 passed in …`.
      Fail: any `failed` or `error` count.

- [ ] **D2. Clean up the copies** (about 30 MB). Run it even if it carries my mark, once you are done.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-161/check && S=.work/SIMP-D1-155/confirm
      rm -rf "${D:?}" && echo cleaned
      ```
      Pass: `cleaned`.

---

## Known limits

- Accepted limit (SIMP-D1-161 F4): the per-scope tables on the eval page have no route recall column; route recall is shown per system overall only.
- Accepted limit (SIMP-D1-161 F5): a relative `--tree-db` path that looks like NAME=PATH (for example `run=2/tree.db`) is read as a named copy when no file named `run` exists; it fails loudly, and `./run=2/tree.db` works.
- Accepted limit (SIMP-D1-161 F7): route recall has no paired difference against today, because today's recall has no tree and routes nothing; compare route recall between tree systems directly.
- Accepted limit (SIMP-D1-161 F9): if building the addressed tree fails on its very first node, the error over-warns that the copy is half-built; its advice (start again from a fresh copy) is still correct.
- Not covered: whether the addressed tree recalls better. That is the paid benchmark run, SIMP-D1-162.
- Not covered: live recall. Nothing here changes what the recall hook shows; the addressed tree exists only on copies.
- An epic ticket that has its own subject gets two nodes (`scope/subject/epic` for its own memories, `scope/epic`
  for its subject-less children). Built as designed; the benchmark will show whether it matters.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `<user>` on PATH for this terminal window |
| `python -c "import sqlite3; …backup(…)"` | Copies a database safely with SQLite's backup, even while it is in WAL mode |
| `<user> memory tree address --db COPY` | Builds the addressed tree on a copy; refuses the live database and a copy with a tree |
| `<user> memory tree show SCOPE --db COPY` | Prints a scope's nodes on a copy |
| `<user> memory eval sample` | Draws real messages from conversation history (read-only) |
| `<user> memory eval pool … --tree-db [NAME=]PATH` | Runs every recall system on the copies, no model call |
| `<user> memory eval judge … --dry-run` | Prints the judge's size and cost estimate; no call, no spend |
| `python .work/SIMP-D1-161/fake_judged.py POOL OUT` | Writes random ratings so the page can be looked at; no model call |
| `<user> memory eval report` | Writes the Markdown and the HTML page; `--open` opens it |
| `python -m pytest FILES` | Runs the tests |

Nothing here writes anything outside `.work/SIMP-D1-161/check` unless a step says so. Nothing spends money.
