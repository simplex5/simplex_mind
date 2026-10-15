# Memory tree backfill — manual tests (SIMP-L3-032)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-10-15_memory-tree-backfill-manual-tests_reviewed.md`. Ticket SIMP-L3-032 closes only on your marks.

**Verified against:** 022dea13119d396e67d6c4b28261699a9516af0d
**Covers:** src/utils/agent_skills/memory/memory_tree_backfill.py, src/utils/agent_skills/memory/memory_tree.py, src/utils/agent_skills/memory/memory_tree_cli.py, src/utils/agent_skills/backup_db.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this piece does: `simplex memory tree draft` proposes a tree for every existing memory as a
file, the agent names the groups, you review it, and `simplex memory tree apply <file>` checks the
file, backs up all databases and loads it. Your real tree was loaded this way on 2026-10-15 at
22:35 UTC (backup `database/backups/20261015-223510Z`).

**How this checklist keeps your memory safe:** section A only reads your real database.
Sections B–E run in a **throwaway copy**: a second checkout at
`~/projects/simplex_mind-backfill-check` holding the backup taken just before your tree was loaded
(so its tree is empty). Everything drafted, loaded or written there stays in the copy, and
section F deletes it.

Run every command inside a Claude session in `~/projects/simplex_mind`, typed after `!`. Each
command is self-contained (the ones for the copy start with `cd` inside parentheses).

## Prerequisites

- [x ] The branch is develop and carries the code:
      ```
      ! git branch --show-current && git log --oneline -1 022dea1 | cut -c1-40
      ```
      Pass: `develop`, then `022dea1 feat: memory tree backfill - sim`.
      Fail: another branch name, or `fatal: bad object` (pull first).

---

## A. Your real tree is loaded and no memory changed (read-only)

- [ x] **A1. Every memory is unchanged since the backup taken just before the load.**
      ```
      ! q="select id, content_hash, type, importance, scope, is_active, superseded_by, created_at, authored_at, expires_at, tags, context, length(embedding) from memory_entries where id <= 222 order by id"; cmp <(sqlite3 database/memory/memory.db "$q") <(sqlite3 database/backups/20261015-223510Z/memory.db "$q") && echo "ENTRIES IDENTICAL"
      ```
      Pass: `ENTRIES IDENTICAL`. Fail: a `cmp: ... differ` line.
      (Memories #1–#222 existed at the backup; anything newer is left out. If you retired one of
      them since, it shows as a difference — that is your change, not a loss.)

- [ x] **A2. No active memory is left outside the tree.**
      ```
      ! sqlite3 database/memory/memory.db "select count(*) from memory_entries e where is_active = 1 and not exists (select 1 from memory_node_links l where l.entry_id = e.id)"
      ```
      Pass: `0`. A number above 0 counts memories with no place in the tree.
      **Expected — do not report:** a memory written after the load (by any session since) has no
      place until it is filed, so the count may be 1 or 2 later today; check its id is above 222.

- [x ] **A3. All links came from the backfill.**
      ```
      ! sqlite3 database/memory/memory.db "select source, count(*) from memory_node_links group by source"
      ```
      Pass: `backfill|185`. A later `write|N` line is a memory filed with `--path` since — fine.
      <!-- src: memory_tree.py link_many(source='backfill') -->

- [x] **A4. The cad tree is there, with the baffle memory #163 under main panels.**
      ```
      ! venv/bin/simplex memory tree show cad/main-panels --members | grep "#163" | cut -c1-60; venv/bin/simplex memory tree show cad | tail -1
      ```
      Pass: one line `      #163 [fact, importance 9] BX-02 baffles, the user 2026-10-` (cut at 60 characters), then
      `12 node(s), 83 memory link(s)` (the cad root plus its 11 groups).
      <!-- src: memory_tree_cli.py show -->

- [ x] **A5. The database integrity check is clean.**
      ```
      ! venv/bin/simplex doctor 2>&1 | grep "db integrity"
      ```
      Pass: `[ OK ] db integrity: 4 database(s): FKs + integrity clean`.

## B. Set up the throwaway copy

- [ x] **B1. Create the copy with the pre-load backup.**
      ```
      ! git worktree add --detach ~/projects/simplex_mind-backfill-check 022dea1 && mkdir -p ~/projects/simplex_mind-backfill-check/database/memory && cp database/backups/20261015-223510Z/memory.db ~/projects/simplex_mind-backfill-check/database/memory/ && cp database/tickets.db projects.yaml ~/projects/simplex_mind-backfill-check/ && mv ~/projects/simplex_mind-backfill-check/tickets.db ~/projects/simplex_mind-backfill-check/database/ && cp .work/SIMP-L3-032/tree-L3.yaml ~/projects/simplex_mind-backfill-check/ && echo COPY READY
      ```
      Pass: `COPY READY` (git also prints a `HEAD is now at 022dea1` line).
      Fail: `already exists` — an earlier run was not cleaned up; run F1 first, then B1 again.

## C. Draft and the checks before loading (in the copy)

- [x ] **C1. Draft places every memory.**
      ```
      ! (cd ~/projects/simplex_mind-backfill-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py draft --out ~/projects/simplex_mind-backfill-check/draft.yaml)
      ```
      Pass: `OK draft written to /Users/<user>/projects/simplex_mind-backfill-check/draft.yaml: 39 node(s), 185 of 185 active memories placed`,
      then a `Next: name and describe every node, ...` line.
      <!-- src: memory_tree_cli.py draft; memory_tree_backfill.py draft, DRAFT_JOIN = 0.75 -->

- [x ] **C2. The raw draft cannot be loaded until every group has a description.**
      ```
      ! (cd ~/projects/simplex_mind-backfill-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py apply draft.yaml --dry-run | cut -c1-60)
      ```
      Pass: `ERROR 1 problem(s) in draft.yaml:`, then
      `  39 node(s) have no description: avionics-software/unsorted` (cut at 60 characters).

- [ x] **C3. A broken file lists every problem at once and loads nothing.** The command makes a
      copy of your reviewed tree with three faults: #163 swapped for a memory that does not exist,
      a group 4 levels deep, and the wing-root description blanked.
      ```
      ! (cd ~/projects/simplex_mind-backfill-check && sed -e 's/^      - 163 /      - 99999 /' -e 's#path: "cad/slits"#path: "cad/a/b/c/d"#' -e 's#description: "The BX-02 wing root.*#description: ""#' tree-L3.yaml > broken.yaml && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py apply broken.yaml --dry-run || echo "REFUSED exit=$?")
      ```
      Pass: four lines:
      `ERROR 3 problem(s) in broken.yaml:`,
      `  node 16 (cad/main-panels): memory #99999 does not exist`,
      `  node 19 (cad/a/b/c/d): 'cad/a/b/c/d' is 4 levels below its root 'cad': at most 3 are allowed`,
      `  1 node(s) have no description: cad/wing-root`, then `REFUSED exit=1`.

- [ x] **C4. A dry run of the reviewed tree writes nothing.**
      ```
      ! (cd ~/projects/simplex_mind-backfill-check && a=$(shasum database/memory/memory.db) && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py apply tree-L3.yaml --dry-run | tail -1 && b=$(shasum database/memory/memory.db) && [ "$a" = "$b" ] && echo "DATABASE UNCHANGED")
      ```
      Pass: `would place 185 of 185 active memories`, then `DATABASE UNCHANGED`.

## D. Loading (in the copy)

- [ x] **D1. Apply backs up first, then loads the tree.**
      ```
      ! (cd ~/projects/simplex_mind-backfill-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py apply tree-L3.yaml | sed -n '1,2p;$p')
      ```
      Pass: three lines:
      `OK backup /Users/<user>/projects/simplex_mind-backfill-check/database/backups/` followed by
      the current UTC time, then
      `OK node avionics-software/unsorted added ("unsorted", 24 keywords, embedding BAAI/bge-small-en-v1.5)`,
      then `placed 185 of 185 active memories`.
      **Expected — do not report:** `embedding unavailable` instead of the model name only means
      the local embedding model is not installed; the groups still work by keywords.
      <!-- src: memory_tree_backfill.py apply; backup_db.py backup_all -->

- [ x] **D2. Running it again adds nothing and keeps every group.**
      ```
      ! (cd ~/projects/simplex_mind-backfill-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py apply tree-L3.yaml | tail -2)
      ```
      Pass: `OK 0 link(s) added, 185 already present, under 35 node(s)`, then
      `placed 185 of 185 active memories`.
      (This is what lets an interrupted load be finished by running it again.)

- [x ] **D3. Draft refuses once a tree exists.**
      ```
      ! (cd ~/projects/simplex_mind-backfill-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py draft --out ~/projects/simplex_mind-backfill-check/draft2.yaml || echo "REFUSED exit=$?")
      ```
      Pass: `ERROR the tree already has 35 node(s); draft is for an empty tree — use simplex memory tree show`,
      then `REFUSED exit=1`.

## E. A memory the file does not list is named, never dropped (in the copy)

- [ x] **E1. Write a memory after the draft, then check the file again.**
      ```
      ! (cd ~/projects/simplex_mind-backfill-check && N=$(~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_write.py --type fact --importance 3 --scope global --content "Backfill checklist probe fact written in the throwaway copy on purpose; it never reaches the real memory database." 2>/dev/null | sed -n 's/^OK Memory entry created with ID \([0-9]*\).*/\1/p') && echo "N=$N" && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py apply tree-L3.yaml --dry-run | grep -E "^(would place|unplaced #$N:)")
      ```
      Pass: `N=223` (write it here: ____), then `would place 185 of 186 active memories`, then
      `unplaced #223: not in the draft file (written after the draft)`.
      Fail: no `unplaced` line — the new memory would have been skipped silently.

## F. Clean up

- [x ] **F1. Delete the copy.**
      ```
      ! git worktree remove --force ~/projects/simplex_mind-backfill-check && git worktree list | grep -c backfill-check
      ```
      Pass: `0`.

---

## Known limits

- Accepted limit (SIMP-L3-032 F5): if a group entry in the tree file is broken, apply reports a missing description for it only after the entry is fixed — one extra dry run, nothing written.
- Accepted limit (SIMP-L3-032 F6): in rare cases the draft names two neighbouring groups too alike (e.g. `cluster` and `cluster-2`); apply --dry-run refuses the file and the group is renamed by hand before loading.
- The `unsorted` groups are ordinary groups for now. Their special treatment in recall (matched the old way, behind their own gate) is piece 4 (SIMP-L3-033); until then a new memory may be offered an unsorted group in its `SUGGEST` lines.
- Refining the groups (splitting cad/main-panels and the like) is SIMP-L3-043; sorting the 25 unsorted memories with you is SIMP-L3-040.
- Nothing uses the tree for recall yet (piece 4).
- The `simplex memory tree` form runs against the real database, so in the copy the script is called by its path.

## Dev command appendix

| Command | What it does |
|---|---|
| `sqlite3 database/memory/memory.db "..."` | Reads the real database (section A) |
| `venv/bin/simplex memory tree show` | Shows the real tree. Reads only |
| `venv/bin/simplex doctor` | Health checks. Reads only |
| `git worktree add --detach ~/projects/simplex_mind-backfill-check 022dea1` | Makes the throwaway checkout |
| `memory_tree_cli.py draft` (in the copy) | Writes a draft file; reads the database only |
| `memory_tree_cli.py apply <file> --dry-run` (in the copy) | Checks a tree file; writes nothing |
| `memory_tree_cli.py apply <file>` (in the copy) | Backs up the copy's databases, loads the tree into the copy |
| `memory_write.py` (in the copy) | Writes one probe memory to the copy's database |
| `git worktree remove --force ~/projects/simplex_mind-backfill-check` | Deletes the copy |

No step spends money or pushes anything. The local embedding model runs on your Mac.
