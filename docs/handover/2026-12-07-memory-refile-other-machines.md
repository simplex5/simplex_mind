# Hand-over: re-sort the memory tree on every other machine (SIMP-L3-090)

From the Mac session (L3), 2026-12-07. For the sessions on D1 (Linux), D2 (Windows) and D4.
Each machine's memory databases are local, so the Mac could only re-sort its own. The code change
reaches you with the pull; the re-sort below is work each machine does itself, with its user.

## What arrives with the pull

- `memory_write.py` refuses a command-line write that has no `--path` when its scope has groups, and
  lists them. The agent names the group. Detail: [rule 310](../rules/310-memory-tools.md).
- The weekly upkeep adds no group to a built tree. It lists the sets of alike memories waiting in
  `unsorted` as `WAITING` lines of `simplex memory tree maintain`.
- A `--supersedes` whose text is word for word the old entry's is refused. It used to answer success
  and change nothing.

## Why your tree needs the re-sort

Measured on the Mac's database, on a copy:

- Since 2026-10-22 a write with no `--path` was filed under the group whose description scored
  highest, at 0.60 or more. That bar is under the embedding's floor: 76 of 79 memories of *other*
  projects scored 0.60 or more against some group of one project.
- 126 of 131 automatically filed memories went to a group, 5 to `unsorted`. About half of the 126
  were in an unrelated group (65 by the Mac session's reading).
- Two thirds of the wrong ones had no fitting group at all: the tree had gained no topic group since
  its first build, because nothing ever reached `unsorted` for the upkeep to grow from.
- No threshold separates right from wrong: at 0.70, 53% of the wrong and 24% of the right fall under it.
- Also found: shipped systems typed `event` (out of recall after 14 days), and memories in the wrong
  scope (general preferences outside `you`, a fact about one project filed under another).

Your numbers will differ. The cause is the same on every machine.

## The procedure

Open a ticket on your machine first. One step at a time; the user rules before anything is applied.

1. **Back up.** `simplex backup`. Its folder is the undo; put the path on the ticket.
2. **Work on a copy.** Copy `database/memory/` to a scratch folder. Score and trial there, through
   `memory_db.use_db(<copy>)`, never on the live files.
3. **List what was filed automatically.** Per scope, every active memory whose link has source
   `write`: id, group, first 170 characters. Appendix A.
4. **Label each one**, by what the memory is about and never by its score:
   - right;
   - wrong, a better existing group fits (name it);
   - wrong, no group fits (name the group it would need).
   Collect the missing groups: three or more memories on one subject make a group.
   Mark also a lasting fact typed `event`, and a memory in the wrong scope.
5. **Write the proposal file** for the user, one line per memory (Appendix B's format), with the new
   groups and a one-line description each. Say that the labels are your judgment.
6. **The user rules.** Apply nothing before. The user may rename groups or strike lines.
7. **Trial the apply script on the copy**, then run it live (Appendix B). Order: new groups, moves,
   types, scopes.
8. **Check:**
   - no active memory is left without a group, and no link crosses scopes (the script stops otherwise);
   - `simplex memory explain "<a question the user would ask>"` shows the memory under its new group,
     for two examples the user knows.
9. **Name what waits.** `simplex memory tree maintain --dry-run`; propose a group name to the user for
   each `WAITING` line.
10. Record on your ticket: the backup path, the counts, what was not looked at.

## Traps the Mac session met

- A move is `link` under the new group, then `unlink` from the old one, in that order, so a failure
  never leaves a memory without a group.
- `--path` on a superseding write adds a group beside the inherited one. It does not move the memory.
- Change a type or a scope in place (`memory_db.update_entry`), so ids and text stay. A scope change
  is refused while the memory hangs under a node of its old scope: unlink first, link after.
- After moving, rebuild the member keywords of every group touched, the old ones too
  (`memory_tree.rebuild_nodes`). Otherwise the old group keeps the words of what left it.
- An empty group may be left behind. Tell the user; do not remove it on your own.
- The Mac runs the combined layout (one `memory.db`). The script in Appendix B was never run on the
  split layout (one store per scope). There, read its three marked places before the trial: node ids
  are per store, and a scope change moves the row to another store.
- A project with `commit_db: true` keeps its `memory.db` in its own repository. The re-sort changes
  that file; committing it there is the user's decision.

## Not covered by the Mac's pass

- Memories placed by the first build (link source `backfill`) were read but not scored.
- Writes with nobody to choose (the dashboard, `simplex distill --approve`, the weekly file step) are
  still filed by score: SIMP-L3-092.

## Appendix A: list the automatically filed memories

Run with the venv's python from the checkout, on the copy.

```python
import sys
from pathlib import Path
sys.path.insert(0, "src/utils/agent_skills")
from memory import memory_db

SQL = """SELECT e.id, e.type, e.scope, n.path,
                substr(replace(e.content, char(10), ' '), 1, 170) AS head
         FROM memory_entries e
         JOIN memory_node_links l ON l.entry_id = e.id
         JOIN memory_nodes n ON n.id = l.node_id
         WHERE e.is_active = 1 AND l.source = 'write'
         ORDER BY e.scope, n.path, e.id"""

with memory_db.use_db(Path(sys.argv[1])):          # the copy: a file (combined) or a folder (split)
    for row in memory_db.read_scopes(None, SQL):
        print(row["id"], row["type"], row["path"], "|", row["head"])
```

## Appendix B: the proposal file and the script that applies it

The file, as the user reads and rules on it. `now` is the group the memory hangs under today; the
script stops at the first memory whose groups differ from it.

```
## New groups

### <scope>/<slug>
<one line: what the group holds>
- <ID> | wrong | now <scope>/<group> | <first 100 characters>

## Moves to an existing group

### to <scope>/<group>
- <ID> | wrong | now <scope>/<group> | <first 100 characters>

## Type
- <ID> | -> fact under <scope>/<group> | now <scope>/<group> | <first 100 characters>

## Scope
- <ID> | <old scope> -> <new scope>, under <new scope>/<group> | now <old scope>/<group> | <first 100 characters>
```

A memory in the Type section that also moves is listed under its move as well; the Type line names
the group it ends in.

```python
"""usage: apply_refile.py <proposal.md> <copy>     trial on a copy
          apply_refile.py <proposal.md> --live     the live database, after simplex backup"""
import re
import sys
from pathlib import Path

sys.path.insert(0, "src/utils/agent_skills")
from memory import memory_db, memory_tree  # noqa: E402


def parse(path):
    groups, moves, types, scopes = [], [], [], []
    section, target, want_desc = None, None, False
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("## "):
            section, target = line[3:].split(":")[0].split(" (")[0], None
            continue
        if line.startswith("### "):
            target = line[4:].removeprefix("to ").strip()
            want_desc = section == "New groups"
            continue
        if want_desc and line and not line.startswith("- "):
            groups.append((target, line))
            want_desc = False
            continue
        if not line.startswith("- ") or " | " not in line:
            continue
        cells = [c.strip() for c in line[2:].split(" | ")]
        mid, now = cells[0], [p.strip() for p in cells[2].removeprefix("now ").split(",")]
        if section in ("New groups", "Moves to an existing group"):
            moves.append((mid, target, now))
        elif section == "Type":
            types.append((mid, re.search(r"under (\S+)", cells[1]).group(1), now))
        elif section == "Scope":
            m = re.match(r"(\S+) -> (\S+), under (\S+)", cells[1])
            scopes.append((mid, m.group(1), m.group(2), m.group(3), now))
    return groups, moves, types, scopes


def must(ok, what):
    if not ok:
        raise SystemExit(f"STOP {what}")


def entry(mid):
    got = memory_db.get_entry(mid)
    must(got.get("success"), f"{mid}: {got.get('error')}")
    return got["entry"]


def run(proposal):
    groups, moves, types, scopes = parse(proposal)
    print(f"proposal: {len(groups)} groups, {len(moves)} moves, {len(types)} types, {len(scopes)} scopes")
    touched, moved_to = set(), {}
    for path, desc in groups:
        res = memory_tree.add_node(path, description=desc)
        must(res.get("success"), f"add {path}: {res.get('error')}")
    for mid, target, now in moves:
        must(entry(mid)["is_active"], f"{mid} is retired")
        have = memory_tree.links_of(mid)
        must(sorted(have) == sorted(now), f"{mid}: the file says now {now}, the database says {have}")
        res = memory_tree.link(mid, target, source="manual")            # the new group first
        must(res.get("success"), f"link {mid} under {target}: {res.get('error')}")
        for old in have:
            if old != target:
                res = memory_tree.unlink(mid, old)
                must(res.get("success"), f"unlink {mid} from {old}: {res.get('error')}")
        must(memory_tree.links_of(mid) == [target], f"{mid}: under {memory_tree.links_of(mid)}")
        touched.update(have + [target])
        moved_to[mid] = target
    for mid, group, now in types:
        e = entry(mid)
        must(e["is_active"] and e["type"] == "event", f"{mid}: type {e['type']}")
        must(memory_tree.links_of(mid) == [moved_to.get(mid, now[0])] == [group], f"{mid}: not under {group}")
        res = memory_db.update_entry(mid, type="fact")
        must(res.get("success"), f"retype {mid}: {res.get('error')}")
    for mid, old, new, group, now in scopes:
        e = entry(mid)
        must(e["is_active"] and e["scope"] == old, f"{mid}: scope {e['scope']}")
        have = memory_tree.links_of(mid)
        must(sorted(have) == sorted(now), f"{mid}: the file says now {now}, the database says {have}")
        for path in have:                                               # unlink before the scope change
            must(memory_tree.unlink(mid, path).get("success"), f"unlink {mid} from {path}")
        res = memory_db.update_entry(mid, scope=new)                    # SPLIT LAYOUT: moves the row to another store
        must(res.get("success") and entry(mid)["scope"] == new, f"re-scope {mid}: {res.get('error')}")
        for extra in memory_tree.links_of(mid):
            if extra != group:
                memory_tree.unlink(mid, extra)
        res = memory_tree.link(mid, group, source="manual")
        must(res.get("success") and memory_tree.links_of(mid) == [group], f"link {mid} under {group}")
        touched.update(have + [group])
    # SPLIT LAYOUT: node ids are per store; rebuild each scope's touched nodes with its own ids.
    by_scope = {}
    for row in memory_db.read_scopes(None, "SELECT id, path, scope FROM memory_nodes WHERE is_active = 1"):
        if row["path"] in touched:
            by_scope.setdefault(row["scope"], []).append(row["id"])
    for scope, ids in by_scope.items():
        memory_tree.rebuild_nodes(ids, scope)
    # SPLIT LAYOUT: a link and its memory sit in one store, so these two reads hold per store.
    orphans = sum(r["n"] for r in memory_db.read_scopes(None, """
        SELECT COUNT(*) AS n FROM memory_entries e WHERE is_active = 1 AND NOT EXISTS (
            SELECT 1 FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id
            WHERE l.entry_id = e.id AND n.is_active = 1)"""))
    cross = sum(r["n"] for r in memory_db.read_scopes(None, """
        SELECT COUNT(*) AS n FROM memory_node_links l JOIN memory_entries e ON e.id = l.entry_id
        JOIN memory_nodes n ON n.id = l.node_id WHERE e.scope != n.scope"""))
    must(orphans == 0 and cross == 0, f"{orphans} active memories with no group, {cross} links across scopes")
    print(f"OK {len(moves)} moved, {len(types)} retyped, {len(scopes)} re-scoped, {len(touched)} groups rebuilt")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    if sys.argv[2] == "--live":
        run(sys.argv[1])
    else:
        with memory_db.use_db(Path(sys.argv[2])):
            run(sys.argv[1])
```
