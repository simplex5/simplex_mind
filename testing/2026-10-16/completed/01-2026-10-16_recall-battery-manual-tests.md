# Recall battery — manual tests (SIMP-D1-098)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-16_recall-battery-manual-tests_reviewed.md`. Ticket SIMP-D1-098 closes only on your marks.

**Verified against:** 1ebdf0d (A1, B1 and D1 corrected on 2026-10-20 against 26b85aa)
**Covers:** src/utils/agent_skills/memory/recall_battery.py, src/utils/agent_skills/memory/memory_tree_cli.py, src/utils/agent_skills/memory/memory_db.py, src/utils/agent_skills/memory/memory_tree.py, src/utils/agent_skills/memory/memory_recall.py, src/simplex_cli/cli.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this checks: the scoring settings were moved into one object without changing what live
recall shows; the tree tools can work on a copy of memory.db and refuse the live one; the new
`simplex memory battery` command copies the database, checks a case file, runs every case under
every scoring variant, and gives the same report twice. It does **not** judge the scoring itself:
that is the battery's result, which you get as its own report once the labels and the tree are approved.

Everything below writes only to a scratch folder `/tmp/sm-battery-check/`, never to your live
databases. Run the steps in one terminal window, in order: later steps use `$SNAP` from C1.

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`. A `!` command does not keep
      `$SNAP` between steps, so run this checklist in a terminal, not through `!`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git log -1 --format=%h` prints `1ebdf0d` or a later commit.
- [ ] Make the scratch folder:
      ```
      mkdir -p /tmp/sm-battery-check && rm -f /tmp/sm-battery-check/*
      ```

---

## A. The test suite

- [ ] **A1. The whole suite passes with the new code.**
      ```
      python -m pytest
      ```
      Pass: the last line reads `N passed, 1 skipped in` followed by a time, with no `failed` or `error` (N was 1097 at 1ebdf0d and grows as tests are added: 1360 at 26b85aa).
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.

## B. Live recall is unchanged

- [ ] **B1. Recall still picks what it picked before, and your memories are still unfiled.**
      ```
      simplex memory explain "the windows ingest task keeps failing on the desktop scheduler" | grep -A2 ADMITTED
      ```
      Pass: `ADMITTED:` then a line starting `  #138 kw` that ends in `path: unfiled  shared: …`.
      (Until 2026-10-17 a second line `  #152 combined` followed; #152 is an event of 2026-10-03 and recall
      drops events older than 14 days, EVENT_MAX_AGE_DAYS, so it is no longer admitted.)
      <!-- src: memory_recall.py explain; output captured 2026-10-16 on develop 3d5dc5a -->
      Fail: other ids, or a `path:` other than `unfiled`.
      Expected, do not report: this is the same answer the old recall gave. On this machine the
      tree is built only in copies (your decision of 2026-10-15), so every memory stays unfiled.
- [ ] **B2. The live memory.db has no tree.**
      ```
      python -c "import sqlite3; c=sqlite3.connect('file:database/memory/memory.db?mode=ro', uri=True); print('nodes:', c.execute('select count(*) from memory_nodes').fetchone()[0])"
      ```
      Pass: `nodes: 0`.
      Fail: any other number. Re-run this same command after section D: it must still print `nodes: 0`.

## C. Snapshot: a copy of memory.db

- [ ] **C1. The snapshot command makes a copy and prints its path.**
      ```
      SNAP=$(simplex memory battery snapshot --out /tmp/sm-battery-check/snap.db | sed -n 's/^snapshot: //p'); echo "SNAP=$SNAP"; ls -la "$SNAP"
      ```
      Pass: `SNAP=/tmp/sm-battery-check/snap.db`, then an `ls` line for that file of about 1.4 MB or more.
      <!-- src: recall_battery.py cmd_snapshot "snapshot: {out}" -->
      Fail: `SNAP=` with nothing after it, or `No such file`. Paste what the command printed.
- [ ] **C2. It never overwrites a file.**
      ```
      simplex memory battery snapshot --out "$SNAP"
      ```
      Pass: `ERROR /tmp/sm-battery-check/snap.db already exists; a snapshot never overwrites`.
      <!-- src: recall_battery.py cmd_snapshot -->
      Fail: `snapshot: …` (it wrote over the file).
- [ ] **C3. It refuses the live database as its destination.**
      ```
      simplex memory battery snapshot --out database/memory/memory.db
      ```
      Pass: `ERROR database/memory/memory.db is the live memory database; a snapshot is a copy`.
      <!-- src: recall_battery.py cmd_snapshot -->
      Fail: `snapshot: …`.

## D. The tree tools on a copy (`--db`)

- [ ] **D1. A dry run on the copy reads the draft and writes nothing.**
      ```
      simplex memory tree apply database/memory/battery/memory_tree_draft-20261016-034732Z.yaml --dry-run --db "$SNAP" > /tmp/sm-battery-check/dry.txt; grep "would place" /tmp/sm-battery-check/dry.txt; grep -c "^unplaced" /tmp/sm-battery-check/dry.txt; grep -c "not in the draft file (written after the draft)" /tmp/sm-battery-check/dry.txt
      ```
      Pass: `would place N of M active memories`, then two equal numbers U, and N + U = M (on 2026-10-20:
      `would place 318 of 416 active memories`, `98`, `98`). The unplaced lines are printed after the summary.
      <!-- src: memory_tree_cli.py _apply "would place … of … active memories" -->
      Fail: `ERROR … problem(s)`, or an unplaced line with any other reason.
      Expected, do not report: memories written after the draft (2026-10-16 03:47 UTC) are listed
      as unplaced. The draft only knows the memories that existed when it was made.
- [ ] **D2. Apply on the copy backs up only the copy and builds the tree there.**
      ```
      simplex memory tree apply database/memory/battery/memory_tree_draft-20261016-034732Z.yaml --db "$SNAP" | grep -E "^OK backup|^OK [0-9]+ link|^placed"
      ```
      Pass: three lines:
      - `OK backup /tmp/sm-battery-check/snap.pre-apply-…Z.db`, a file beside the copy and not under `database/backups/`
      - `OK 318 link(s) added, 0 already present, under 51 node(s)`
      - `placed N of M active memories`, the same N and M as in D1
      <!-- src: memory_tree_cli.py _apply; memory_tree_backfill.py apply (pre-apply backup) -->
      Fail: an `OK backup` path under `database/backups/`, which would mean it backed up the live
      databases, or an `ERROR` line.
- [ ] **D3. The copy has the tree; the live database does not.**
      ```
      simplex memory tree show app_test2 --db "$SNAP" | head -3; echo ---; simplex memory tree show app_test2 | head -2
      ```
      Pass: above `---` you see `app_test2  "app_test2"  0 memories  1 keywords`, then indented rows
      such as `  app_test2/aisle-tag  "aisles"  8 memories  19 keywords`. Below `---` you see
      `(no nodes yet)`. Then run B2 again: it prints `nodes: 0`.
      <!-- src: memory_tree_cli.py _show; output captured 2026-10-16 -->
      Fail: nodes below `---`, or B2 printing anything but `nodes: 0`.
- [ ] **D4. `--db` refuses the live database.**
      ```
      simplex memory tree show --db database/memory/memory.db; echo "exit=$?"
      ```
      Pass: `ERROR database/memory/memory.db is the live memory database (/home/simplex/projects/simplex_mind/database/memory/memory.db); use_db needs a copy`, then `exit=2`.
      <!-- src: memory_db.py use_db ValueError; memory_tree_cli.py main exit 2 -->
      Fail: a tree listing, or `exit=0`.

## E. The battery

- [ ] **E1. The case file checks out against the copy.**
      ```
      simplex memory battery check --file database/memory/recall_battery_app_test2.yaml --db "$SNAP"
      ```
      Pass: `ok: 19 cases`.
      <!-- src: recall_battery.py main "ok: {len(cases)} cases" -->
      Fail: `ERROR N problem(s) in …`. Paste the problem lines.
- [ ] **E2. A broken case file is refused, with the problem named.**
      ```
      sed 's/^- id: M2$/- id: M1/' database/memory/recall_battery_app_test2.yaml > /tmp/sm-battery-check/broken.yaml; simplex memory battery check --file /tmp/sm-battery-check/broken.yaml --db "$SNAP"; echo "exit=$?"
      ```
      Pass: `ERROR 1 problem(s) in /tmp/sm-battery-check/broken.yaml:`, then
      `  case 2 (M1): id M1 listed twice (also case 1)`, then `exit=1`.
      <!-- src: recall_battery.py _problems and the duplicate case-id check; output captured 2026-10-16 -->
      Fail: `ok: 19 cases`.
- [ ] **E3. A full run writes the report (about a minute).**
      ```
      time simplex memory battery run --file database/memory/recall_battery_app_test2.yaml --db "$SNAP" --sweep --tree as-built,refiled --out /tmp/sm-battery-check/a.md
      ```
      Pass: `report: /tmp/sm-battery-check/a.md`, then a `real` time of a few minutes at most.
      <!-- src: recall_battery.py main "report: {args.out}" -->
      Fail: an `ERROR` line. `ERROR … embedding …` means the local embedding model did not load.
      Expected, do not report: the numbers in this report are not the battery's result. The labels
      and the tree are still waiting for your approval.
- [ ] **E4. The same inputs give the same report, byte for byte.**
      ```
      simplex memory battery run --file database/memory/recall_battery_app_test2.yaml --db "$SNAP" --sweep --tree as-built,refiled --out /tmp/sm-battery-check/b.md && cmp /tmp/sm-battery-check/a.md /tmp/sm-battery-check/b.md && echo SAME
      ```
      Pass: `report: /tmp/sm-battery-check/b.md`, then `SAME`.
      Fail: `cmp` prints `differ: byte …`.
- [ ] **E5. The report states the embedding model and lists every variant.**
      ```
      grep -E "^\| prompt embedding|^\| variants" /tmp/sm-battery-check/a.md
      ```
      Pass: two lines: `| variants | V0, V1, V2, V3, V4, V5 |` and
      `| prompt embedding | BAAI/bge-small-en-v1.5 (local fastembed); a run where it does not load is refused |`.
      <!-- src: recall_battery.py report header -->
      Fail: either line missing.
- [ ] **E6. The run refuses to write its report over the snapshot.**
      ```
      simplex memory battery run --file database/memory/recall_battery_app_test2.yaml --db "$SNAP" --out "$SNAP"; echo "exit=$?"
      ```
      Pass: `ERROR --out /tmp/sm-battery-check/snap.db is the --db snapshot; the report goes to another file`, then `exit=2`.
      <!-- src: recall_battery.py main --out check -->
      Fail: `report: …`, or `exit=0`.

## F. Cleanup

- [ ] **F1. Remove the scratch folder.**
      ```
      rm -rf /tmp/sm-battery-check && echo removed
      ```
      Pass: `removed`.

---

## Known limits

- Accepted limit (SIMP-D1-098 F3): `simplex memory explain --eval` replaying a past prompt from its stored terms ignores a non-default scoring variant's turn weights and word cap. Nothing calls it with a non-default variant today, and the battery rebuilds every case from its own saved turn text.
- Accepted limit (SIMP-D1-098 F13): `simplex memory battery check` shows an id listed in both must_show and ok_to_show only once that case's other problems are fixed, so it can take a second check run to see it.
- Accepted limit (SIMP-D1-098 F14): on macOS and Windows, a `--out` path that differs from the snapshot's only in upper/lower case is not recognised as the snapshot, so it would be overwritten. Type the path as the snapshot command printed it.
- Accepted limit (SIMP-D1-098 F15): the duplicate-id problem line in `simplex memory battery check` says "twice" even when an id is listed three times.
- The snapshot holds today's active memories: a memory retired after a case's time is missing from that case's pool. A memory's expiry date is compared with the day of the run.
- Not covered here: the quality of the scoring (that is the battery's result), and Windows and macOS (only Linux D1 was run). The document lines (CLAUDE.md, manifest.md, systems.md, PRIVACY.md) were checked against the code by a reviewer, not by a step here.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `python -m pytest` | Runs the brain's test suite (about 3 minutes); writes nothing outside temp folders |
| `simplex memory explain "<message>"` | Shows what recall would pick for a message; read-only |
| `simplex memory battery snapshot --out <file>` | Copies the live memory.db to a new file; never overwrites |
| `simplex memory tree apply <draft> [--dry-run] --db <copy>` | Builds the draft tree in the copy; backs up the copy first; no model spend (local embeddings) |
| `simplex memory tree show [path] --db <copy>` | Lists the copy's tree; read-only |
| `simplex memory battery check --file <yaml> --db <copy>` | Checks a case file against the copy; read-only |
| `simplex memory battery run --file <yaml> --db <copy> [--sweep] [--tree as-built,refiled] --out <md>` | Runs every case under every variant; writes only the report (and a temp copy it deletes); no model spend |
| `cmp a b` | Compares two files byte for byte |

Nothing here writes anything unless a step says so.
