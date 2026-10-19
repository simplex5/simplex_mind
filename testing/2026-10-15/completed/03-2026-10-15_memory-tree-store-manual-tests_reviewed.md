# Memory tree store — manual tests (SIMP-L3-031)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-10-15_memory-tree-store-manual-tests_reviewed.md`. Ticket SIMP-L3-031 closes only on your marks.

**Verified against:** 92210dd
**Covers:** src/utils/agent_skills/memory/memory_db.py, src/utils/agent_skills/memory/memory_tree.py, src/utils/agent_skills/memory/memory_tree_cli.py, src/utils/agent_skills/memory/memory_write.py, src/simplex_cli/cli.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this piece does: memory.db gained a tree of **contexts** (nodes), each with keywords, and
memories can be filed under them. Nothing uses the tree for recall yet (piece 4), and your real
tree is still empty (piece 3 builds it).

**How this checklist keeps your memory safe:** section A only reads your real database.
Sections B–E run in a **throwaway copy**: a second checkout at
`~/projects/simplex_mind-tree-check` with a copy of your memory.db. Everything they add, file or
retire happens in the copy, and section F deletes it.

Run every command inside a Claude session in `~/projects/simplex_mind`, typed after `!`. Each
command is self-contained (the ones for the copy start with `cd` inside parentheses).

## Prerequisites

- [ x] The branch is develop and carries the code:
      ```
      ! git branch --show-current && git log --oneline -1 92210dd
      ```
      Pass: `develop`, then a line starting `92210dd fix: memory tree suggestions list only nodes`.
      Fail: another branch name, or `fatal: bad object` (pull first).

---

## A. Your real database was upgraded and lost nothing (read-only)

- [x ] **A1. memory.db is at version 6 and has the three tree tables.**
      ```
      ! sqlite3 database/memory/memory.db "pragma user_version; select name from sqlite_master where name in ('memory_nodes','node_keywords','memory_node_links') order by name"
      ```
      Pass: `6`, then `memory_node_links`, `memory_nodes`, `node_keywords` (one per line).
      <!-- src: memory_db.py MIGRATIONS (6, _migration_6_memory_tree) -->

- [ x] **A2. Every memory is unchanged since the backup taken just before the upgrade.**
      ```
      ! q="select id, content_hash, type, importance, scope, is_active, superseded_by, created_at, authored_at, expires_at, tags, context, length(embedding) from memory_entries where id <= 215 order by id"; cmp <(sqlite3 database/memory/memory.db "$q") <(sqlite3 database/backups/20261015-214301Z/memory.db "$q") && echo "ENTRIES IDENTICAL"
      ```
      Pass: `ENTRIES IDENTICAL`. Fail: a `cmp: ... differ` line.
      (Memories #1–#215 existed at the backup; the query leaves out anything written after it.
      If you ran `simplex memory retire` or approved a sweep on one of them since, it shows as a
      difference — that would be your change, not a loss.)

- [x ] **A3. The memory table's structure is unchanged.**
      ```
      ! cmp <(sqlite3 database/memory/memory.db ".schema memory_entries") <(sqlite3 database/backups/20261015-214301Z/memory.db ".schema memory_entries") && echo "SCHEMA IDENTICAL"
      ```
      Pass: `SCHEMA IDENTICAL`.

- [x] **A4. Your real tree is empty and the command is wired up.**
      ```
      ! venv/bin/simplex memory tree show
      ```
      Pass: `(no nodes yet)` then `0 node(s), 0 memory link(s)`.
      <!-- src: memory_tree_cli.py show; cli.py COMMANDS ("memory", "tree") -->

- [ x] **A5. The database integrity check is clean.**
      ```
      ! venv/bin/simplex doctor 2>&1 | grep "db integrity"
      ```
      Pass: `[ OK ] db integrity: 4 database(s): FKs + integrity clean`.

## B. Set up the throwaway copy

- [ x] **B1. Create the copy.**
      ```
      ! git worktree add --detach ~/projects/simplex_mind-tree-check 92210dd && mkdir -p ~/projects/simplex_mind-tree-check/database/memory && cp database/memory/memory.db ~/projects/simplex_mind-tree-check/database/memory/ && cp projects.yaml ~/projects/simplex_mind-tree-check/ && echo COPY READY
      ```
      Pass: `COPY READY` (git also prints a `HEAD is now at 92210dd` line).
      Fail: `already exists` — an earlier run was not cleaned up; run F1 first, then B1 again.

## C. Contexts in the copy

- [x ] **C1. Add two cad contexts.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py add cad/fabrication --desc "What is made, ordered, and from which vendor" && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py add cad/fabrication/what-is-made --name "what is already made" --desc "Parts already fabricated and delivered")
      ```
      Pass: two lines,
      `OK node cad/fabrication added ("fabrication", <k> keywords, embedding BAAI/bge-small-en-v1.5)` and
      `OK node cad/fabrication/what-is-made added ("what is already made", <k> keywords, embedding BAAI/bge-small-en-v1.5)`.
      **Expected — do not report:** `embedding unavailable` instead of the model name only means the
      local embedding model is not installed; the node still works by keywords.

- [x ] **C2. A near-duplicate name is refused.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py add cad/fabrication/what-is-mad --desc "typo twin")
      ```
      Pass: `ERROR cannot add cad/fabrication/what-is-mad ("what is mad"): too similar to existing sibling cad/fabrication/what-is-made ("what is already made", similarity 0.96); pass --allow-similar to add it anyway`.
      <!-- src: memory_tree.py add_node sibling check, SIBLING_SIMILARITY = 0.8 -->

- [ x] **C3. Three levels below the project root is the limit.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py add cad/fabrication/what-is-made/deep --desc "third level"; ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py add cad/fabrication/what-is-made/deep/deeper --desc "fourth level")
      ```
      Pass: `OK node cad/fabrication/what-is-made/deep added (...)`, then
      `ERROR 'cad/fabrication/what-is-made/deep/deeper' is 4 levels below its root 'cad': at most 3 are allowed`.
      <!-- src: memory_tree.py MAX_DEPTH = 3 -->

## D. Filing memories in the copy

- [ x] **D1. File the baffle memory #163 under "what is already made".**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py link 163 cad/fabrication/what-is-made)
      ```
      Pass: `OK memory #163 linked under cad/fabrication/what-is-made`.

- [ x] **D2. A cad memory cannot be filed under a global context.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py add global/workflow --desc "How the user and the agent work" && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py link 163 global/workflow)
      ```
      Pass: `OK node global/workflow added (...)`, then
      `ERROR refused: the memory's scope is cad, global/workflow is in scope global; a memory links under its own scope's nodes, or anywhere when global`.
      This is the project isolation rule: a cad memory can never surface in another project through the tree.

- [ x] **D3. The tree shows #163 in its place.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py show cad --members)
      ```
      Pass: the `cad/fabrication/what-is-made  "what is already made"  1 memories  <k> keywords` line,
      under it `#163 [fact, importance 9] BX-02 baffles, the user 2026-10-12: ...`, and a last line
      `4 node(s), 1 memory link(s)`.

- [ x] **D4. The context learned words from #163.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py keywords cad/fabrication/what-is-made | grep -E "^baffle ")
      ```
      Pass: one line `baffle  <weight>  member` (the word comes from #163's text, so it is only there because of D1).
      **Expected — do not report:** words are stored stemmed (`fabricat`, `deliver`, `everyth`), so
      "fabricated", "fabrication" and "fabricating" all match the same keyword.

- [x ] **D5. A new memory filed with --path, and suggestions without it.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_write.py --type fact --importance 6 --scope cad --path cad/fabrication --content "Checklist copy probe: the side panels are ordered from SendCutSend in 3 mm aluminium" 2>&1 | grep -E "^OK|Refused"; ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_write.py --type fact --importance 6 --scope cad --content "Checklist copy probe two: the rail brackets were delivered by Xometry and already fitted" 2>&1 | grep -E "SUGGEST|^OK")
      ```
      Pass: `OK linked under cad/fabrication` and an `OK Memory entry created with ID ...` line for
      the first; for the second, `SUGGEST --path cad/fabrication (...)` and/or
      `SUGGEST --path cad/fabrication/what-is-made (...)`, **no** `global/workflow` suggestion,
      and an `OK Memory entry created` line.
      <!-- src: memory_write.py _suggest, memory_tree.nearest_nodes with _linkable_scopes, SUGGEST_MIN_SCORE = 0.6 -->

- [ x] **D6. A bad path refuses the whole write.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && N0=$(sqlite3 database/memory/memory.db "select count(*) from memory_entries"); ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_write.py --type fact --importance 6 --scope cad --path cad/no-such-node --content "Checklist copy probe three: this must not be written" 2>&1 | grep -E "Refused|^OK"; N1=$(sqlite3 database/memory/memory.db "select count(*) from memory_entries"); echo "before=$N0 after=$N1")
      ```
      Pass: `ERROR Refused: --path cad/no-such-node: no active node 'cad/no-such-node'. Nearest nodes: ...`
      and `before=` equal to `after=`.

## E. Retiring a memory takes its words off its context (in the copy)

- [ x] **E1. Retire #163 in the copy, then count its context's member keywords.**
      ```
      ! (cd ~/projects/simplex_mind-tree-check && ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_retire.py 163 --reason "checklist copy" 2>&1 | head -1; ~/projects/simplex_mind/venv/bin/python src/utils/agent_skills/memory/memory_tree_cli.py keywords cad/fabrication/what-is-made | grep -c member)
      ```
      Pass: `OK retired #163: checklist copy`, then `0`. (Before this step D4 showed member keywords,
      so `0` proves the retire removed them.) This retires #163 **in the copy only**.

- [x ] **E2. The real #163 is untouched.**
      ```
      ! sqlite3 database/memory/memory.db "select id, is_active from memory_entries where id=163"
      ```
      Pass: `163|1`.

## F. Clean up

- [x ] **F1. Delete the copy.**
      ```
      ! git worktree remove --force ~/projects/simplex_mind-tree-check && git worktree list | grep -c tree-check
      ```
      Pass: `0`.

---

## Known limits

- Accepted limit (SIMP-L3-031 F8): an entry that expires by date while still marked active keeps its words on its tree nodes until the node is next rebuilt; a ticket renumber's text rewrite does not rebuild keywords.
- Accepted limit (SIMP-L3-031 F10): not covered by tests: a write with several --path values onto a retired twin, and a global write whose identical twin is project-scoped; both go through the same per-path branch that is tested.
- `move`, `merge` and `unlink` are covered by the automated tests only.
- The `simplex memory tree` form runs against the real database, so in the copy the script is called by its path.

## Dev command appendix

| Command | What it does |
|---|---|
| `sqlite3 database/memory/memory.db "..."` | Reads the real database (section A) |
| `venv/bin/simplex memory tree show` | Shows the real tree. Reads only |
| `git worktree add --detach ~/projects/simplex_mind-tree-check 92210dd` | Makes the throwaway checkout |
| `memory_tree_cli.py add/link/show/keywords` (in the copy) | Tree commands; write only to the copy |
| `memory_write.py ... --path` (in the copy) | Writes a memory to the copy's database |
| `memory_retire.py 163` (in the copy) | Retires #163 in the copy only |
| `git worktree remove --force ~/projects/simplex_mind-tree-check` | Deletes the copy |

No step spends money or pushes anything. The local embedding model runs on your Mac.
