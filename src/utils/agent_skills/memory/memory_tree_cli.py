"""
Tool: Memory Tree CLI (SIMP-L3-031)
Purpose: `simplex memory tree <sub>` — show and manage the memory tree's
         context nodes (memory_tree.py holds the store).

Usage:
    simplex memory tree show [path] [--members] [--json] [--db COPY]
    simplex memory tree add <path> [--desc "..."] [--name "..."] [--allow-similar]
    simplex memory tree move <path> <new-parent>
    simplex memory tree merge <src> <dst>
    simplex memory tree link <entry_id> <path>
    simplex memory tree unlink <entry_id> <path>
    simplex memory tree keywords <path> [--db COPY]
    simplex memory tree draft [--out PATH] [--join 0.75] [--db COPY]
    simplex memory tree apply <file> [--dry-run] [--db COPY]
    simplex memory tree maintain [--dry-run]
    simplex memory tree address --db COPY

Every subcommand takes --json (the result dict). Errors print ERROR <message>
and exit 1; nothing is deleted (a merged node is deactivated). draft and apply
file a machine's existing memories once (memory_tree_backfill.py, SIMP-L3-032);
maintain is the weekly upkeep the memory sweep runs (build once ready, file the
unplaced, grow nodes out of unsorted; SIMP-D1-147), exit 1 when a step failed.
--db runs show, keywords, draft and apply on a copy of memory.db instead of the
live one (memory_db.use_db, SIMP-D1-098); a refused --db exits 2. address
builds the addressed tree (nodes = scope/subject/ticket) on a copy with no
tree, for the recall benchmark (SIMP-D1-161); its --db is required and a
refused copy exits 1.

Exit codes: 0 done, 1 refused, 2 usage.
"""

import argparse
import contextlib
import json
import sys
from pathlib import Path

try:
    from . import memory_db, memory_tree, memory_tree_backfill
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import memory_db
    import memory_tree
    import memory_tree_backfill

MEMBER_CHARS = 70   # --members: the head of each memory shown


def _fail(message: str, as_json: bool) -> int:
    print(json.dumps({"success": False, "error": message}) if as_json else f"ERROR {message}")
    return 1


def _show_lines(node: dict, members: bool) -> list:
    indent = "  " * node["depth"]
    lines = [f"{indent}{node['path']}  \"{node['name']}\"  {node['memories']} memories  "
             f"{len(node['keywords'])} keywords"]
    if members:
        for m in node.get("members", []):
            head = " ".join((m["content"] or "").split())[:MEMBER_CHARS]
            lines.append(f"{indent}    {m['id']} [{m['type']}, importance {m['importance']}] {head}")
    for child in node["children"]:
        lines.extend(_show_lines(child, members))
    return lines


def _show(args) -> int:
    result = memory_tree.get_tree(args.path, members=args.members)
    if not result["success"]:
        return _fail(result["error"], args.json)
    if args.json:
        print(json.dumps(result, default=str))
        return 0
    lines = []
    for root in result["roots"]:
        lines.extend(_show_lines(root, args.members))
    print("\n".join(lines) if lines else "(no nodes yet)")
    print(f"{result['nodes']} node(s), {result['links']} memory link(s)")
    return 0


def _keywords(args) -> int:
    result = memory_tree.keywords(args.path)
    if not result["success"]:
        return _fail(result["error"], args.json)
    if args.json:
        print(json.dumps(result, default=str))
        return 0
    for kw in result["keywords"]:
        print(f"{kw['term']}  {kw['weight']:.2f}  {','.join(kw['sources'])}")
    return 0


def _unplaced_lines(result: dict) -> list:
    return [f"unplaced {u['id']}: {u['reason']}" for u in result["unplaced"]]


def _draft(args) -> int:
    result = memory_tree_backfill.draft(args.out, join=args.join)
    if not result["success"]:
        return _fail(result["error"], args.json)
    if args.json:
        print(json.dumps(result, default=str))
        return 0
    print(f"OK draft written to {result['path']}: {result['nodes']} node(s), "
          f"{result['placed']} of {result['active']} active memories placed")
    for line in _unplaced_lines(result):
        print(line)
    print(f"Next: name and describe every node, then simplex memory tree apply {result['path']} --dry-run")
    return 0


def _apply(args) -> int:
    result = memory_tree_backfill.apply(args.file, dry_run=args.dry_run)
    if args.json:
        print(json.dumps(result, default=str))
        return 0 if result["success"] else 1
    if not result["success"]:
        if result.get("errors"):
            print(f"ERROR {result['error']}:")
            for error in result["errors"]:
                print(f"  {error}")
            return 1
        return _fail(result["error"], False)
    if args.dry_run:
        for node in result["nodes"]:
            print(f"would {node['status']} {node['path']}  \"{node['name']}\"  {node['memories']} memories")
        print(f"would place {result['placed']} of {result['active']} active memories")
    else:
        print(f"OK backup {result['backup']}")
        for node in result["nodes"]:
            if node["status"] == "kept":
                print(f"OK node {node['path']} kept (already in the tree)")
            else:
                print(f"OK node {node['path']} added (\"{node['name']}\", {node['keywords']} keywords, "
                      f"embedding {node['embedding']})")
        links = result["links"]
        print(f"OK {links['added']} link(s) added, {links['existing']} already present, "
              f"under {len(links['nodes'])} node(s)")
        print(f"placed {result['placed']} of {result['active']} active memories")
    for line in _unplaced_lines(result):
        print(line)
    return 0


def _maintain(args) -> int:
    result = memory_tree_backfill.maintain(dry_run=args.dry_run)
    if args.json:
        print(json.dumps(result, default=str))
    else:
        print(f"{'OK' if result['success'] else 'ERROR'} {result['summary']}")
        for group in result.get("waiting", []):   # no group is added here: an agent proposes a name to the user
            print(f"  WAITING {group['scope']}: {' '.join(group['memories'])} (about: {', '.join(group['terms'])})")
        for error in result["errors"]:
            print(f"  {error}")
    return 0 if result["success"] else 1


def _address(args) -> int:
    result = memory_tree_backfill.build_addressed(args.copy)
    if not result["success"]:
        return _fail(result["error"], args.json)
    if args.json:
        print(json.dumps(result, default=str))
        return 0
    print(f"OK addressed tree built on {result['path']}: {result['nodes']} nodes, "
          f"{result['ticketed']} memories under a ticket node, {result['unsorted']} under unsorted")
    for scope, counts in result["scopes"].items():
        print(f"  {scope}: {counts['nodes']} nodes, {counts['memories']} memories ({counts['unsorted']} unsorted)")
    if result["not_found"]:
        print(f"WARN {len(result['not_found'])} ticket ids not found: {', '.join(result['not_found'][:10])}")
    if result["refusals"]:
        refused = ["{} {}: {}".format(r["entry_id"], r["path"], r["error"]) for r in result["refusals"][:10]]
        print(f"WARN {len(result['refusals'])} link(s) refused: {'; '.join(refused)}")
    for item in result["unplaced"]:
        print(f"unplaced {item['id']}: {item['reason']}")
    return 0


def _finish(result: dict, as_json: bool) -> int:
    if not result["success"]:
        return _fail(result["error"], as_json)
    print(json.dumps(result, default=str) if as_json else f"OK {result['message']}")
    return 0


def _run(args) -> int:
    if args.command == "draft":
        return _draft(args)
    if args.command == "apply":
        return _apply(args)
    if args.command == "maintain":
        return _maintain(args)
    if args.command == "address":
        return _address(args)
    if args.command == "show":
        return _show(args)
    if args.command == "keywords":
        return _keywords(args)
    if args.command == "add":
        result = memory_tree.add_node(args.path, description=args.desc, name=args.name,
                                      allow_similar=args.allow_similar)
    elif args.command == "move":
        result = memory_tree.move_node(args.path, args.new_parent)
    elif args.command == "merge":
        result = memory_tree.merge_node(args.src, args.dst)
    elif args.command == "link":
        result = memory_tree.link(args.entry_id, args.path, source="manual")
    else:
        result = memory_tree.unlink(args.entry_id, args.path)
    return _finish(result, args.json)


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print the result as JSON")
    on_copy = argparse.ArgumentParser(add_help=False)
    on_copy.add_argument("--db", type=Path, metavar="COPY",
                         help="work on this copy of memory.db instead of the live one (it must exist)")
    ap = argparse.ArgumentParser(description="The memory tree: context nodes, their keywords and the "
                                             "memories under them (SIMP-L3-028)")
    sub = ap.add_subparsers(dest="command")
    p = sub.add_parser("show", parents=[common, on_copy], help="the nodes, indented by level")
    p.add_argument("path", nargs="?", help="a node or scope root (default: the current scope and you)")
    p.add_argument("--members", action="store_true", help="list the memories under each node")
    p = sub.add_parser("add", parents=[common], help="add a context node")
    p.add_argument("path")
    p.add_argument("--desc", help="what the context holds (keywords and embedding are built from it)")
    p.add_argument("--name", help="display name (default: the last segment, hyphens as spaces)")
    p.add_argument("--allow-similar", action="store_true", help="add even though a sibling is near-identical")
    p = sub.add_parser("move", parents=[common], help="re-parent a node and its subtree")
    p.add_argument("path")
    p.add_argument("new_parent")
    p = sub.add_parser("merge", parents=[common], help="fold a node into another; the source is deactivated")
    p.add_argument("src")
    p.add_argument("dst")
    for name, verb in (("link", "hang a memory under a node"), ("unlink", "take a memory from under a node")):
        p = sub.add_parser(name, parents=[common], help=verb)
        p.add_argument("entry_id", help="a memory id (SIMP-M-D1-012, or an id from before v7: 12)")
        p.add_argument("path")
    p = sub.add_parser("keywords", parents=[common, on_copy], help="a node's terms, highest weight first")
    p.add_argument("path")
    p = sub.add_parser("draft", parents=[common, on_copy], help="write a draft tree placing every active memory (reads the databases only)")
    p.add_argument("--out", type=Path, help="the draft file (default: database/memory/memory_tree_draft-<UTC>.yaml; "
                                         "with --db, beside the copy)")
    p.add_argument("--join", type=float, default=memory_tree_backfill.DRAFT_JOIN,
                   help=f"cosine at which two groups merge (default {memory_tree_backfill.DRAFT_JOIN})")
    p = sub.add_parser("apply", parents=[common, on_copy], help="check a draft file, back up, then add its nodes and links")
    p.add_argument("file", type=Path)
    p.add_argument("--dry-run", action="store_true", help="check and print the plan; write nothing")
    p = sub.add_parser("maintain", parents=[common], help="the weekly upkeep: build once ready, file the unplaced "
                                                          "memories, grow nodes out of unsorted")
    p.add_argument("--dry-run", action="store_true", help="compute and print what it would do; write nothing")
    p = sub.add_parser("address", parents=[common], help="build the addressed tree (scope/subject/ticket) on a "
                                                         "copy of memory.db with no tree (SIMP-D1-161)")
    # Its own --db (not on_copy): build_addressed enters use_db itself.
    p.add_argument("--db", dest="copy", type=Path, required=True, metavar="COPY",
                   help="the copy of memory.db to build on (the live one is refused)")
    args = ap.parse_args(argv)

    if args.command is None:
        ap.print_usage(sys.stderr)
        print("error: a subcommand is required (show, add, move, merge, link, unlink, keywords, draft, apply, maintain, address)",
              file=sys.stderr)
        return 2
    with contextlib.ExitStack() as stack:
        if getattr(args, "db", None) is not None:
            try:
                stack.enter_context(memory_db.use_db(args.db))
            except ValueError as e:
                _fail(str(e), args.json)
                return 2
        return _run(args)


if __name__ == "__main__":
    sys.exit(main())
