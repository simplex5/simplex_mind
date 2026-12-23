"""
Tool: Memory Writer
Purpose: Append to daily logs and add entries to SQLite database

This tool handles the "write" side of persistent memory:
- Append events/notes to today's daily log (database/memory/logs/YYYY-MM-DD.md)
- Add structured entries to SQLite for searchability
- Sync between markdown files and database

Usage:
    python src/utils/agent_skills/memory/memory_write.py --content "Important fact"
    python src/utils/agent_skills/memory/memory_write.py --content "Had meeting about X" --type event
    python src/utils/agent_skills/memory/memory_write.py --content "Learned that Y" --type insight --importance 8
    python src/utils/agent_skills/memory/memory_write.py --log-only --content "Quick note"  # Only to daily log
    python src/utils/agent_skills/memory/memory_write.py --db-only --content "Structured fact"  # Only to SQLite
    python src/utils/agent_skills/memory/memory_write.py --update-memory "New preference line"  # Append to MEMORY.md

Dependencies:
    - pathlib (stdlib)
    - json (stdlib)
    - datetime (stdlib)

Output:
    JSON result with success status
"""

import os
import sys
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

# Paths
try:
    from .._common import REPO_ROOT as _REPO_ROOT, cli_finish
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT, cli_finish
MEMORY_DIR = _REPO_ROOT / "database" / "memory"
MEMORY_FILE = MEMORY_DIR / "MEMORY.md"
LOGS_DIR = MEMORY_DIR / "logs"

# Import memory_db functions
try:
    from .memory_db import (add_entry, supersede_entry, find_similar_entries, resolve_scope, visible_scopes,
                            duplicate_refusal, add_daily_log as db_add_daily_log)
except ImportError:
    try:
        from memory_db import (add_entry, supersede_entry, find_similar_entries, resolve_scope, visible_scopes,
                               duplicate_refusal, add_daily_log as db_add_daily_log)
    except ImportError:
        def add_entry(**kwargs):
            return {"success": False, "error": "memory_db not available"}
        def supersede_entry(old_id, **kwargs):
            return {"success": False, "error": "memory_db not available"}
        def find_similar_entries(content, min_coverage=0.6, limit=3):
            return []
        def resolve_scope(scope):
            return scope or BRAIN_SCOPE
        def visible_scopes(scope):
            return (scope,) if scope == YOU_SCOPE else (scope, YOU_SCOPE)
        def db_add_daily_log(**kwargs):
            return {"success": False, "error": "memory_db not available"}
        def duplicate_refusal(dup):
            return None

try:
    from . import hook_state as _hook_state
except ImportError:
    try:
        import hook_state as _hook_state
    except ImportError:
        _hook_state = None

try:
    from . import recall_miss as _recall_miss
except ImportError:
    try:
        import recall_miss as _recall_miss
    except ImportError:
        _recall_miss = None

try:
    from . import memory_tree as _memory_tree
except ImportError:
    try:
        import memory_tree as _memory_tree
    except ImportError:
        _memory_tree = None

BRAIN_SCOPE = 'simplex_mind'   # memory_db's: the scope with no project active (SIMP-D1-180)
YOU_SCOPE = 'you'
# --scope global is refused since the scope split (SIMP-D1-180): one line naming the two choices.
GLOBAL_REFUSED = ("--scope global no longer exists: use --scope you (a rule about how the user works, "
                  "true everywhere) or --scope simplex_mind (brain development)")


def _sees(scope: Optional[str], other: str) -> bool:
    """True when an entry of scope `other` is visible to a write in `scope`
    (memory_db.visible_scopes: its own scope plus 'you'; 'you' alone for a
    'you' write)."""
    seen = visible_scopes(resolve_scope(scope) or BRAIN_SCOPE)
    return seen is None or other in seen


# Near-duplicate guard (SIMP-D2-094; MemPalace check_duplicate adopted).
# Coverage = share of the new entry's content tokens already present in one
# existing active entry (absolute, SIMP-D2-083). Bands:
#   >= DUP_REFUSE_COVERAGE with >= DUP_REFUSE_MIN_TOKENS tokens and the hit
#     VISIBLE to the new entry (same scope, or 'you') -> refuse, print the
#     exits memory_db.supersede_entry accepts (--supersedes / --allow-duplicate)
#   same band but the hit lives in a scope the write does not see -> WARN, write proceeds
#   >= DUP_WARN_COVERAGE -> WARN, write proceeds
# Every outcome is logged to hooks.db (memory_write / dup) for retuning.
DUP_REFUSE_COVERAGE = 0.85
DUP_REFUSE_MIN_TOKENS = 6   # = memory_db.DUP_MIN_TOKENS since SIMP-D2-098: under it neither band applies
DUP_WARN_COVERAGE = 0.6


def _log_dup(outcome: str, reason: str = "") -> None:
    if _hook_state is None:
        return
    try:
        _hook_state.log_event("memory_write", None, "dup", outcome, reason=reason)
    except Exception:
        pass


def check_duplicate(content: str, scope: Optional[str], allow_duplicate: bool = False) -> Dict[str, Any]:
    """Apply the bands. Returns {"refuse": bool, "error": str|None,
    "warning": str|None, "hit": dict|None}; logs the outcome."""
    hits = find_similar_entries(content, min_coverage=DUP_WARN_COVERAGE, limit=1)
    if not hits:
        _log_dup("clean")
        return {"refuse": False, "error": None, "warning": None, "hit": None}
    hit = hits[0]
    new_scope = resolve_scope(scope) or BRAIN_SCOPE
    visible = _sees(new_scope, hit["scope"])
    pct = int(hit["coverage"] * 100)
    reason = f"{hit['id']} cov={hit['coverage']:.2f} scope={hit['scope']} new_scope={new_scope}"
    strong = hit["coverage"] >= DUP_REFUSE_COVERAGE and hit["signal_tokens"] >= DUP_REFUSE_MIN_TOKENS
    if strong and visible and not allow_duplicate:
        replace = (f"--supersedes {hit['id']}" if hit["scope"] == new_scope
                   else f"--supersedes {hit['id']} --scope {hit['scope']}")
        error = (f"Refused: near-duplicate of {hit['id']} ({pct}% of this entry's words are already "
                 f"in it, scope {hit['scope']}): \"{hit['snippet']}\" — if this replaces it, rerun with "
                 f"{replace}; if both should exist, rerun with --allow-duplicate.")
        _log_dup("refused", reason)
        return {"refuse": True, "error": error, "warning": None, "hit": hit}
    where = f"scope {hit['scope']}" + ("" if visible else " — a scope this write does not see, not consolidated")
    warning = (f"WARN near-duplicate of {hit['id']} ({pct}% overlap, {where}): \"{hit['snippet']}\" "
               f"— consider --supersedes {hit['id']} or `simplex memory retire {hit['id']} --reason ...`")
    _log_dup("warned", reason + (" allow_duplicate" if allow_duplicate and strong and visible else ""))
    return {"refuse": False, "error": None, "warning": warning, "hit": hit}


def _nearest(content: str, scope: str) -> list:
    """memory_tree.nearest_nodes for the write's scope; [] on any failure."""
    try:
        return _memory_tree.nearest_nodes(content, scope) if _memory_tree is not None else []
    except Exception:
        return []


def check_paths(paths: List[str], content: str, scope: Optional[str]) -> Optional[str]:
    """The refusal for the first --path the write cannot be filed under
    (SIMP-L3-031, R10): no active node at it, or the scope rule refuses it for
    the write's scope. None when every path is good. The message lists up to
    3 nearest nodes the write may link under, or 'none'; check_link's own
    leading 'refused: ' is dropped, the message already starts with it."""
    write_scope = resolve_scope(scope) or BRAIN_SCOPE
    for path in paths:
        if _memory_tree is None:
            return f"Refused: --path {path}: the memory tree is unavailable"
        error = _memory_tree.check_link(write_scope, path)
        if error:
            if error.startswith("refused: "):
                error = error[len("refused: "):]
            near = _nearest(content, write_scope)
            listed = ", ".join(f"{p} ({s:.2f})" for p, s in near) if near else "none"
            return f"Refused: --path {path}: {error}. Nearest nodes: {listed}"
    return None


GROUP_DESC_CHARS = 140     # a group's description in the no---path refusal is cut to this
GROUP_DESC_SHORT = 60      # ...and to this on a scope with more than GROUPS_LONG_LIST groups
GROUPS_LONG_LIST = 40


def _groups(write_scope: str) -> List[tuple]:
    """The scope's topic groups, [(path, description)] in tree order: every
    active node below the scope root except its unsorted holder."""
    rows = _memory_tree.memory_db.read_scopes(
        [write_scope], "SELECT path, description FROM memory_nodes WHERE is_active = 1 "
                       "AND parent_path IS NOT NULL AND scope = ?", [write_scope])
    groups = [(r["path"], r["description"] or "") for r in rows if not _memory_tree.is_unsorted(r["path"])]
    return sorted(groups, key=lambda g: g[0].split("/"))


def path_refusal(scope: Optional[str], supersedes=None) -> Optional[str]:
    """The refusal for a write with no --path (SIMP-L3-090, user decision
    2026-12-07): the writer names the memory's group, because filing by
    similarity score put about half of new memories under an unrelated group.
    The message lists the scope's groups in tree order with their
    descriptions and no score, and names the unsorted exit. None, the write
    goes on: the tree is not built or the scope is not registered (file_auto
    links nothing either), the scope has no topic group yet (the write goes to
    its unsorted holder, where the weekly upkeep grows groups), or the write
    supersedes an entry linked in this scope (it inherits those links). Any
    failure reads as None: the write is never blocked by a broken tree."""
    if _memory_tree is None:
        return None
    try:
        write_scope = resolve_scope(scope) or BRAIN_SCOPE
        if not _memory_tree.tree_built() or write_scope not in _memory_tree.known_scopes():
            return None
        groups = _groups(write_scope)
        if not groups:
            return None
        if supersedes is not None:
            try:
                from .memory_db import resolve_id
            except ImportError:
                from memory_db import resolve_id
            stored = resolve_id(supersedes)
            if stored and any(p.split("/")[0] == write_scope for p in _memory_tree.links_of(stored)):
                return None
        cut = GROUP_DESC_SHORT if len(groups) > GROUPS_LONG_LIST else GROUP_DESC_CHARS
        lines = []
        for path, desc in groups:
            desc = " ".join(desc.split())
            if len(desc) > cut:
                desc = desc[:cut - 3].rstrip() + "..."
            lines.append(f"  {path}: {desc}" if desc else f"  {path}")
        unsorted = f"{write_scope}/{_memory_tree.UNSORTED}"
        return (f"Refused: no --path. The writer names the memory's group; nothing was written. "
                f"Groups of scope {write_scope}:\n" + "\n".join(lines) +
                f"\nRun the command again with --path <group>. When no group fits: --path {unsorted}, "
                f"and tell the user which new group you would propose.")
    except Exception:
        return None


def _ensure_unsorted(paths: List[str], scope: Optional[str]) -> None:
    """Add the write scope's unsorted holder when a --path names it and it is
    not there yet (a scope whose first tree left nothing unsorted has none),
    so the exit path_refusal names always works. Never raises: a failure
    leaves the path to check_paths, which refuses it."""
    if _memory_tree is None:
        return
    try:
        write_scope = resolve_scope(scope) or BRAIN_SCOPE
        unsorted = f"{write_scope}/{_memory_tree.UNSORTED}"
        if any(p.strip().strip("/") == unsorted for p in paths) and write_scope in _memory_tree.known_scopes() \
                and _memory_tree.check_link(write_scope, unsorted):
            _memory_tree.add_node(unsorted, description=_memory_tree.UNSORTED_DESCRIPTION, allow_similar=True)
    except Exception:
        pass


def file_entry(entry_id: str, content: str, scope: Optional[str], paths: List[str],
               inherit_from: Optional[str] = None) -> Dict[str, Any]:
    """After a successful write: link the new entry under every --path (source
    'write') and under every node of its own scope the superseded entry hung
    under (a predecessor in another scope lends none: SIMP-D1-180); without
    either, file it with memory_tree.file_auto (SIMP-D1-147) and print one
    FILED line to stderr. 'auto' is file_auto's dict, or None: an empty tree
    links nothing and prints nothing; a failed filing on a built tree prints
    the SUGGEST lines of the nearest nodes as before. Never raises."""
    out = {"linked": [], "inherited": [], "auto": None}
    if _memory_tree is None:
        return out
    try:
        for path in paths:
            res = _memory_tree.link(entry_id, path, source="write")
            if res.get("success"):
                out["linked"].append(res["path"])
            else:
                print(f"WARN link under {path} failed: {res.get('error')}", file=sys.stderr)
        write_scope = resolve_scope(scope) or BRAIN_SCOPE
        if inherit_from is not None:
            for path in _memory_tree.links_of(inherit_from):
                if path in out["linked"] or path.split("/")[0] != write_scope:
                    continue
                res = _memory_tree.link(entry_id, path, source="write")
                if res.get("success"):
                    out["inherited"].append(path)
                else:
                    print(f"WARN link under {path} (from {inherit_from}) failed: {res.get('error')}",
                          file=sys.stderr)
        if not out["linked"] and not out["inherited"]:
            out["auto"] = _memory_tree.file_auto(entry_id, content, write_scope)
            auto = out["auto"]
            if auto is not None:
                why = (f"{auto['score']:.2f}" if auto["score"] is not None else
                       f"no group scored {_memory_tree.SUGGEST_MIN_SCORE:.2f} or more")
                print(f"FILED under {auto['path']} (auto, {why})", file=sys.stderr)
            elif _memory_tree.has_nodes(write_scope):
                for path, score in _nearest(content, write_scope):
                    print(f"SUGGEST --path {path} ({score:.2f})", file=sys.stderr)
    except Exception as e:
        print(f"WARN memory tree filing failed: {e}", file=sys.stderr)
    return out

EVENT_RECALL_DAYS = 14   # memory_recall.EVENT_MAX_AGE_DAYS: an older event is never injected
EVENT_RETIRE_DAYS = 45   # memory_sweep's stale-event rule proposes an older event for retirement


def write_notes(entry_type: str, entry: Optional[Dict[str, Any]], scope: Optional[str]) -> List[str]:
    """NOTE lines for a finished CLI write whose type or scope is a common
    slip (SIMP-L3-090): a shipped system typed event drops out of recall, a
    general preference written in a project's scope is weighted down
    everywhere else. They inform; the write stands."""
    notes = []
    written = (entry or {}).get("id") or "<ID>"
    if entry_type == "event":
        notes.append(f"NOTE type event: it leaves recall after {EVENT_RECALL_DAYS} days and is proposed for "
                     f"retirement after {EVENT_RETIRE_DAYS}. Something that stays true (a shipped system, where "
                     f"a thing lives) is a fact: write it again, worded as what is true now, with --type fact "
                     f"--supersedes {written} (the same words again are refused)")
    if entry_type == "preference":
        in_scope = (entry or {}).get("scope") or resolve_scope(scope) or BRAIN_SCOPE
        if in_scope != YOU_SCOPE:
            notes.append(f"NOTE scope {in_scope}: a preference about how the user works in every project belongs "
                         f"in scope you: write it again, worded as a rule that holds everywhere, with "
                         f"--supersedes {written} --scope you --path you/<group> (the same words again are refused)")
    return notes


UNSORTED_NOTE_FROM = 3    # memory_tree_backfill.DRAFT_MIN_CHILD: alike memories from this many on can form a group


def _waiting_groups(scope: str) -> List[Dict[str, Any]]:
    """The groups of alike memories waiting in the scope's unsorted holder,
    as the weekly upkeep reports them (a dry run of it: nothing written)."""
    try:
        from . import memory_tree_backfill
    except ImportError:
        import memory_tree_backfill
    result = memory_tree_backfill.maintain(dry_run=True)
    return [g for g in result.get("waiting", []) if g.get("scope") == scope]


def unsorted_note(tree: Optional[Dict[str, Any]]) -> Optional[str]:
    """A NOTE for a CLI write just filed under an unsorted holder in which a
    group of alike memories waits for a name (SIMP-L3-090): the weekly upkeep
    adds no group on its own any more, so the agent that files there is shown
    the group and proposes a name to the user. None when nothing waits (a
    holder of mixed memories says nothing, however many it has), when the
    holder has under UNSORTED_NOTE_FROM memories (not looked at), and on any
    failure."""
    if _memory_tree is None or not tree:
        return None
    try:
        paths = list(tree.get("linked") or []) + list(tree.get("inherited") or [])
        if tree.get("auto"):
            paths.append(tree["auto"]["path"])
        for path in paths:
            if not _memory_tree.is_unsorted(path):
                continue
            scope = path.split("/")[0]
            rows = list(_memory_tree.memory_db.read_scopes(
                [scope], "SELECT COUNT(*) AS n FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
                         "JOIN memory_entries e ON e.id = l.entry_id WHERE n.path = ? AND e.is_active = 1", [path]))
            if not rows or rows[0]["n"] < UNSORTED_NOTE_FROM:
                continue
            groups = _waiting_groups(scope)
            if groups:
                listed = "; ".join(f"{' '.join(g['memories'])} (about: {', '.join(g['terms'][:4])})" for g in groups)
                return (f"NOTE {path}: {len(groups)} group(s) of alike memories wait for a name, none is added "
                        f"automatically: {listed}. Propose a group name for each to the user")
    except Exception:
        return None
    return None


def _predecessor_scope(given) -> Optional[str]:
    """The scope of the entry `given` names (any form memory_db.resolve_id
    takes), or None when it is not there or cannot be read."""
    try:
        try:
            from .memory_db import resolve_id
        except ImportError:
            from memory_db import resolve_id
        stored = resolve_id(given)
        state = _entry_state(stored) if stored else None
        return state[1] if state else None
    except Exception:
        return None


def _entry_state(entry_id: str):
    """(is_active, scope) of an entry, or None when it is not there: read in
    the store that holds it (SIMP-D1-180)."""
    try:
        from .memory_db import locate_entry, read_scopes
    except ImportError:
        from memory_db import locate_entry, read_scopes
    loc = locate_entry(entry_id)
    if loc is None:
        return None
    rows = list(read_scopes([loc["scope"] or BRAIN_SCOPE],
                            "SELECT is_active, scope FROM memory_entries WHERE id = ?", (loc["id"],)))
    row = rows[0] if rows else None
    return (bool(row["is_active"]), row["scope"] or BRAIN_SCOPE) if row else None


def link_existing(entry_id: str, paths: List[str], scope: Optional[str] = None) -> Dict[str, Any]:
    """--path on a write that resolved to an identical entry already on file:
    link that entry under each path (source 'write'). An identical entry that
    is retired, or in another scope than the write's (a memory links under
    its own scope's nodes only, SIMP-D1-180), is linked nowhere: each path is reported under 'not_linked' with
    the reason (SIMP-L3-031 F9). A link refusal is a WARN on stderr. Never
    raises."""
    out = {"linked": [], "not_linked": []}
    try:
        state = _entry_state(entry_id)
        write_scope = resolve_scope(scope) or BRAIN_SCOPE
        reason = None
        if state is not None and not state[0]:
            reason = "retired"
        elif state is not None and state[1] != write_scope:
            reason = f"in scope {state[1]}"
        if reason:
            out["not_linked"] = [{"path": p, "reason": reason} for p in paths]
            return out
        linked = out["linked"]
        for path in paths:
            res = _memory_tree.link(entry_id, path, source="write")
            if res.get("success"):
                linked.append(res["path"])
            else:
                print(f"WARN link of existing {entry_id} under {path} failed: {res.get('error')}",
                      file=sys.stderr)
    except Exception as e:
        print(f"WARN memory tree filing failed: {e}", file=sys.stderr)
    return out


def _created_since(ids: List[str], since: str) -> set:
    """The ids among `ids` whose created_at is at or after `since`, over every store."""
    try:
        from .memory_db import read_scopes
    except ImportError:
        from memory_db import read_scopes
    marks = ",".join("?" * len(ids))
    return {r[0] for r in read_scopes(
        None, f"SELECT id FROM memory_entries WHERE id IN ({marks}) AND created_at >= ?", [*ids, since])}


def detect_recall_misses(content: str, scope: Optional[str], written_id: Optional[str] = None) -> List[str]:
    """Automatic recall-miss detection (SIMP-L3-030, ruling R1): a write that
    re-records a fact already on file, which recall did not show this session,
    is a miss. Overlap = find_similar_entries at >= DUP_WARN_COVERAGE, visible to
    the write (its scope plus 'you', as check_duplicate rules), the entry just
    written excluded, and so is any entry created at or after the session's
    start stamp. Shown = the memory_recall hook state plus every recall_log
    row of the session. Needs CLAUDE_CODE_SESSION_ID. Fully fail-open: returns
    the entry ids of the new misses, [] on any error."""
    try:
        raw = os.environ.get("CLAUDE_CODE_SESSION_ID")
        if not raw or _recall_miss is None:
            return []
        session_id = _recall_miss.sanitize_session_id(raw)
        new_scope = resolve_scope(scope) or BRAIN_SCOPE
        # Every hit, filtered, THEN capped: cutting first let close matches in
        # another project's scope push a real miss out unlogged.
        hits = find_similar_entries(content, min_coverage=DUP_WARN_COVERAGE, limit=None)
        hits = [h for h in hits if h["id"] != written_id
                and _sees(new_scope, h["scope"])]
        if not hits:
            return []
        # An entry filed during this session is not a miss: recall never had a
        # prompt to show it at. No session-start stamp -> nothing is skipped.
        start = _hook_state.get_session_start(session_id) if _hook_state is not None else None
        if start:
            fresh = _created_since([h["id"] for h in hits], start)
            hits = [h for h in hits if h["id"] not in fresh]
        hits = hits[:3]
        if not hits:
            return []
        shown = _recall_miss.shown_ids(session_id)
        log_id = _recall_miss.latest_log_id(session_id)
        logged = []
        for h in hits:
            if h["id"] in shown:
                continue
            miss = _recall_miss.record_miss(h["id"], session_id, log_id, "overlap-write")
            if not miss.get("existing"):
                logged.append(h["id"])
                print(f"NOTE recall miss logged: memory {h['id']} was already on file but not shown "
                      f"this session (simplex memory miss --list)", file=sys.stderr)
        return logged
    except Exception:
        return []


# Import ticket_db for --ticket cross-reference
_append_note = None
_infer_project = None
try:
    from ..tickets.ticket_db import append_note as _append_note
    from ..project_resolver import infer_project_from_prefix as _infer_project
except ImportError:
    try:
        sys.path.insert(0, str(Path(__file__).parent.parent / "tickets"))
        from ticket_db import append_note as _append_note
        sys.path.insert(0, str(Path(__file__).parent.parent))
        from project_resolver import infer_project_from_prefix as _infer_project
    except ImportError:
        pass


def ensure_directories():
    """Ensure memory directories exist."""
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


def get_today_log_path() -> Path:
    """Get path to today's daily log file."""
    today = datetime.now().strftime('%Y-%m-%d')
    return LOGS_DIR / f"{today}.md"


def append_to_daily_log(
    content: str,
    entry_type: str = 'note',
    timestamp: bool = True,
    category: Optional[str] = None
) -> Dict[str, Any]:
    """
    Append an entry to today's daily log file.

    Args:
        content: The content to append
        entry_type: Type of entry (note, event, insight, task, etc.)
        timestamp: Whether to include timestamp
        category: Optional category tag

    Returns:
        dict with success status
    """
    ensure_directories()
    log_path = get_today_log_path()
    today = datetime.now().strftime('%Y-%m-%d')

    # Create file with header if it doesn't exist
    if not log_path.exists():
        header = f"""# Daily Log: {today}

> Session log for {datetime.now().strftime('%A, %B %d, %Y')}

---

## Events & Notes

"""
        log_path.write_text(header, encoding='utf-8')

    # Format the entry
    time_str = datetime.now().strftime('%H:%M') if timestamp else ''
    type_prefix = f"[{entry_type}]" if entry_type != 'note' else ''
    category_tag = f" #{category}" if category else ''

    if timestamp:
        entry_line = f"- {time_str} {type_prefix} {content}{category_tag}\n"
    else:
        entry_line = f"- {type_prefix} {content}{category_tag}\n"

    # Append to file
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(entry_line)

    return {
        "success": True,
        "path": str(log_path),
        "date": today,
        "entry": entry_line.strip(),
        "message": f"Appended to daily log for {today}"
    }


def _with_project_tag(tags: Optional[List[str]]) -> Optional[List[str]]:
    """Append 'project:<name>' when a project is active (SIMP-D2-022) — lets
    the protocol gate scope its cadence query per project instead of being
    suppressed by any global write. Resolver failures never block a write."""
    try:
        try:
            from ..project_resolver import get_active_project
        except ImportError:
            from project_resolver import get_active_project
        active = get_active_project()
        if active:
            tag = f"project:{active['name']}"
            out = list(tags) if tags else []
            if tag not in out:
                out.append(tag)
            return out
    except Exception:
        pass
    return tags


def write_to_memory(
    content: str,
    entry_type: str = 'fact',
    source: str = 'session',
    importance: int = 5,
    tags: Optional[List[str]] = None,
    context: Optional[str] = None,
    log_to_file: bool = True,
    add_to_db: bool = True,
    scope: Optional[str] = None,
    supersedes: Optional[str] = None,
    authored_at: Optional[str] = None,
    allow_duplicate: bool = False,
    paths: Optional[List[str]] = None,
    require_path: bool = False
) -> Dict[str, Any]:
    """
    Write to both daily log and SQLite database.

    Args:
        content: Memory content
        entry_type: Type (fact, preference, event, insight, task, relationship)
        source: Source (user, inferred, session, external, system)
        importance: Importance level 1-10
        tags: Optional tags
        context: Optional context
        log_to_file: Whether to append to daily log
        add_to_db: Whether to add to SQLite
        scope: None = auto (active project, else 'simplex_mind'); a
               project name, 'simplex_mind' or 'you' (a rule about how the
               user works, true everywhere; SIMP-D2-037, SIMP-D1-180).
               'global' is refused (GLOBAL_REFUSED), nothing written
        supersedes: id of the entry this one replaces (SIMP-D2-093), a text id
               or an id from before v7 (memory_db.resolve_id) — the old
               row is closed in the same transaction and points at the new one,
               in another scope too (memory_db.supersede_entry); with no
               `scope` the new entry is written in the old one's scope; a
               refusal writes nothing
        authored_at: when the fact was decided, if not now (SIMP-D2-093)
        paths: memory-tree nodes to file the entry under (SIMP-L3-031) — every
               one checked before the write, a bad one refuses it
        require_path: refuse a write with no `paths` when its scope has topic
               groups (path_refusal, SIMP-L3-090). The CLI passes True: an
               agent names the group. A caller with nobody to choose (the
               dashboard) leaves it False and the entry is filed by
               memory_tree.file_auto as before

    Returns:
        dict with results from both operations
    """
    results = {
        "success": True,
        "log_result": None,
        "db_result": None
    }

    paths = list(paths or [])
    if scope is not None and scope.strip() == 'global':
        results.update(success=False, error=GLOBAL_REFUSED)
        return results
    if paths and not add_to_db:
        results.update(success=False, error="--path files a memory.db entry; it cannot go with --log-only")
        return results
    if supersedes is not None and scope is None and add_to_db:
        # No --scope: the successor stays in the predecessor's scope (review fix 2, SIMP-D1-180),
        # for its --path checks and filing as for the write.
        scope = _predecessor_scope(supersedes) or scope

    def _db_write():
        # Before the duplicate check and its log line: a refused write leaves no trace.
        refusal = None
        if paths:
            _ensure_unsorted(paths, scope)
            refusal = check_paths(paths, content, scope)
        elif require_path:
            refusal = path_refusal(scope, supersedes)
        if refusal:
            results["db_result"] = {"success": False, "error": refusal}
            results["success"] = False
            results["error"] = refusal
            return
        # Auto-tagged with the active project; the daily log keeps the
        # caller's tags so its category line doesn't become 'project:...'
        fields = dict(content=content, entry_type=entry_type, source=source,
                      importance=importance, tags=_with_project_tag(tags),
                      context=context, scope=scope, authored_at=authored_at)
        if supersedes is not None:
            # Consolidating on purpose — the near-duplicate IS the old entry.
            db_result = supersede_entry(supersedes, **fields)
            if not db_result.get("success") and db_result.get("existing_id") \
                    and "Duplicate" in (db_result.get("error") or ""):
                # The same words again supersede nothing: said, not passed off as a write (SIMP-L3-090).
                # Starts with the brain's own words and keeps existing_id: the dashboard's Fix it reads both.
                refusal = (f"{db_result['error']}: the new text is word for word that of "
                           f"{db_result['existing_id']}; a supersede needs changed wording. Nothing was written")
                results["db_result"] = {"success": False, "error": refusal,
                                        "existing_id": db_result["existing_id"],
                                        "duplicate_of": db_result["existing_id"]}
                results["success"] = False
                results["error"] = refusal
                return
        else:
            verdict = check_duplicate(content, scope, allow_duplicate=allow_duplicate)
            if verdict["warning"]:
                results["dup_warning"] = verdict["warning"]
                print(verdict["warning"], file=sys.stderr)
            if verdict["refuse"]:
                results["db_result"] = {"success": False, "error": verdict["error"],
                                        "duplicate_of": verdict["hit"]["id"]}
                results["success"] = False
                results["error"] = verdict["error"]
                detect_recall_misses(content, scope)
                return
            db_result = add_entry(**fields)
            written = (db_result.get("entry") or {}).get("id") if db_result.get("success") else None
            detect_recall_misses(content, scope, written)
        results["db_result"] = db_result
        if db_result.get('success') and db_result.get('message'):
            results["message"] = db_result['message']
        if db_result.get('success') and db_result.get('entry'):
            tree = file_entry(db_result["entry"]["id"], content, scope, paths,
                              inherit_from=db_result.get("superseded"))
            if any(tree.values()):   # no nodes: the result stays exactly as before the tree
                results["tree"] = tree
        elif paths and db_result.get('existing_id'):
            # An exact duplicate resolves to the entry already on file: file THAT one (F2).
            filed = link_existing(db_result['existing_id'], paths, scope)
            results["tree"] = {"linked_existing": filed["linked"], "not_linked": filed["not_linked"]}
        if not db_result.get('success') and db_result.get('existing_id'):
            # Identical text is on file (SIMP-D4-008): an active row means the fact is
            # recorded, said as such; an inactive one refuses and names the exit.
            refusal = duplicate_refusal(db_result)
            if refusal:
                results["success"] = False
                results["error"] = refusal
            else:
                results["duplicate_existing"] = db_result['existing_id']
                results["message"] = (f"Nothing new written: identical text is already on file as "
                                      f"{db_result['existing_id']} (active, scope "
                                      f"{db_result.get('existing_scope')})")
        elif not db_result.get('success'):
            results["success"] = False
            results["error"] = db_result.get('error', 'memory.db write failed')  # surfaced by cli_finish

    # A supersede or a near-duplicate write can be refused, and a refusal must
    # write NOTHING — so the DB goes first and a refusal skips the daily-log
    # line that would otherwise claim the write happened.
    if add_to_db:
        _db_write()
        if not results["success"]:
            return results

    # Append to daily log
    if log_to_file:
        log_result = append_to_daily_log(
            content=content,
            entry_type=entry_type,
            category=tags[0] if tags else None
        )
        results["log_result"] = log_result
        if not log_result.get('success'):
            results["success"] = False

    if add_to_db:
        db_result = results["db_result"]

        # Embed at write time so semantic search stays current. Best-effort:
        # a missing backend must never block the write itself.
        if db_result.get('success') and db_result.get('entry'):
            try:
                try:
                    from .embed_memory import embed_entry
                except ImportError:
                    from embed_memory import embed_entry
                results["embed_result"] = embed_entry(db_result["entry"]["id"])
            except Exception as e:
                results["embed_result"] = {"success": False, "error": str(e)}

    return results


def append_to_memory_file(
    content: str,
    section: str = 'key_facts'
) -> Dict[str, Any]:
    """
    Append a line to a specific section in MEMORY.md.
    Use sparingly - for truly persistent facts that should always be loaded.

    Args:
        content: Content to append
        section: Section name (user_preferences, key_facts, learned_behaviors, etc.)

    Returns:
        dict with success status
    """
    if not MEMORY_FILE.exists():
        return {"success": False, "error": "MEMORY.md does not exist"}

    full_content = MEMORY_FILE.read_text(encoding='utf-8')

    # Find the section and append
    section_header = f"## {section.replace('_', ' ').title()}"
    lines = full_content.split('\n')
    new_lines = []
    found_section = False
    inserted = False

    for i, line in enumerate(lines):
        new_lines.append(line)

        # Found our section
        if line.strip().lower() == section_header.lower():
            found_section = True
            continue

        # We're in our section, look for the next section or end
        if found_section and not inserted:
            # Check if this is a new section or blank line before next section
            if line.startswith('## ') or (line.strip() == '' and i + 1 < len(lines) and lines[i + 1].startswith('## ')):
                # Insert before this line
                new_lines.insert(-1, f"- {content}")
                inserted = True
            elif line.strip() == '---':
                # Insert before horizontal rule
                new_lines.insert(-1, f"- {content}")
                inserted = True

    # If we found the section but didn't insert (section is at end)
    if found_section and not inserted:
        new_lines.append(f"- {content}")
        inserted = True

    if not found_section:
        return {"success": False, "error": f"Section '{section}' not found in MEMORY.md"}

    # Update the last modified line
    for i, line in enumerate(new_lines):
        if line.startswith('*Last updated:'):
            new_lines[i] = f"*Last updated: {datetime.now().strftime('%Y-%m-%d')}*"
            break

    # Write back
    MEMORY_FILE.write_text('\n'.join(new_lines), encoding='utf-8')

    return {
        "success": True,
        "path": str(MEMORY_FILE),
        "section": section,
        "content": content,
        "message": f"Appended to {section} in MEMORY.md"
    }


def sync_log_to_db(date: Optional[str] = None) -> Dict[str, Any]:
    """
    Sync a daily log file to the SQLite database.

    Args:
        date: Date string (YYYY-MM-DD), defaults to today

    Returns:
        dict with sync results
    """
    if date is None:
        date = datetime.now().strftime('%Y-%m-%d')

    log_path = LOGS_DIR / f"{date}.md"

    if not log_path.exists():
        return {"success": False, "error": f"No log file for {date}"}

    content = log_path.read_text(encoding='utf-8')

    # Extract key events (lines starting with - or *)
    key_events = []
    for line in content.split('\n'):
        line = line.strip()
        if line.startswith('- ') or line.startswith('* '):
            key_events.append(line[2:])

    # Create summary (first non-header, non-empty line or first event)
    summary = key_events[0] if key_events else f"Log for {date}"

    # Sync to DB
    result = db_add_daily_log(
        date=date,
        summary=summary,
        raw_log=content,
        key_events=key_events
    )

    return {
        "success": result.get('success', False),
        "date": date,
        "events_found": len(key_events),
        "db_result": result
    }


def main():
    parser = argparse.ArgumentParser(description='Memory Writer - Write to persistent memory')
    parser.add_argument('--content', required=True, help='Content to write')
    parser.add_argument('--type', default='fact',
                       choices=['fact', 'preference', 'event', 'insight', 'task', 'relationship', 'decision', 'note'],
                       help='Type of memory entry')
    parser.add_argument('--ticket', help='Ticket ID to cross-reference (adds tag and appends note to ticket)')
    parser.add_argument('--source', default='session',
                       choices=['user', 'inferred', 'session', 'external', 'system'],
                       help='Source of the memory')
    parser.add_argument('--importance', type=int, default=5, help='Importance level 1-10')
    parser.add_argument('--tags', help='Comma-separated tags')
    parser.add_argument('--context', help='Context about when/why this was learned')
    parser.add_argument('--scope', help="Recall scope: a project name, 'you' (a rule about how the user "
                        "works, true everywhere) or 'simplex_mind' (brain development). Default: the "
                        "active project (else simplex_mind).")
    parser.add_argument('--supersedes', metavar='ID',
                        help='Replace memory entry ID with this one (SIMP-D2-093): the old row is '
                             'closed in the same transaction and linked to the new one, also when it '
                             'is in another scope. Without --scope the new entry is written in the old '
                             "one's scope. A refusal writes nothing. ID is a text id "
                             '(SIMP-M-D1-012) or an id from before v7 (471, #471).')
    parser.add_argument('--authored', metavar='DATE',
                        help='When the fact was decided, if not now (YYYY-MM-DD or '
                             'YYYY-MM-DD HH:MM:SS UTC) — recency in digest/recall follows this date.')
    parser.add_argument('--allow-duplicate', action='store_true',
                        help='Write even though an existing entry already holds most of these words '
                             '(SIMP-D2-094 near-duplicate guard); the default refuses and names the '
                             'entry, --supersedes replaces it instead.')

    parser.add_argument('--path', action='append', metavar='NODE',
                        help='File the entry under this memory-tree node (repeatable; SIMP-L3-031). Every '
                             'path is checked before the write: an unknown node, or one outside the '
                             "write's scope, refuses it. Without --path the write is refused and the scope's groups "
                             "are listed (SIMP-L3-090): the writer names the group, <scope>/unsorted when none "
                             "fits. A scope with no group yet, and a --supersedes of a filed entry, need none.")

    parser.add_argument('--log-only', action='store_true', help='Only write to daily log file')
    parser.add_argument('--db-only', action='store_true', help='Only write to SQLite database')
    parser.add_argument('--update-memory', action='store_true',
                       help='Append to MEMORY.md instead of daily log')
    parser.add_argument('--section', default='key_facts',
                       help='Section in MEMORY.md to append to')
    parser.add_argument('--no-timestamp', action='store_true', help='Omit timestamp in daily log')
    parser.add_argument('--sync', help='Sync a daily log to DB (date: YYYY-MM-DD)')

    args = parser.parse_args()

    result = None

    # --path files a memory.db entry; the other operations write none (F3)
    if args.path and (args.sync or args.update_memory):
        flag = '--sync' if args.sync else '--update-memory'
        result = {"success": False, "error": f"--path files a memory.db entry; it cannot go with {flag}"}

    # Handle sync operation
    elif args.sync:
        result = sync_log_to_db(args.sync)

    # Handle MEMORY.md update
    elif args.update_memory:
        result = append_to_memory_file(args.content, args.section)

    # Handle normal write
    else:
        tags = args.tags.split(',') if args.tags else None

        # Add ticket ID to tags if --ticket provided
        if args.ticket:
            if tags is None:
                tags = []
            if args.ticket not in tags:
                tags.append(args.ticket)

        # Determine what to write to
        log_to_file = not args.db_only
        add_to_db = not args.log_only

        # Handle 'note' type specially - only goes to log
        if args.type == 'note' and args.path:
            result = {"success": False, "error": "--path files a memory.db entry; --type note is daily-log-only"}
        elif args.type == 'note':
            result = append_to_daily_log(
                content=args.content,
                entry_type='note',
                timestamp=not args.no_timestamp,
                category=tags[0] if tags else None
            )
        else:
            result = write_to_memory(
                content=args.content,
                entry_type=args.type,
                source=args.source,
                importance=args.importance,
                tags=tags,
                context=args.context,
                log_to_file=log_to_file,
                add_to_db=add_to_db,
                scope=args.scope,
                supersedes=args.supersedes,
                authored_at=args.authored,
                allow_duplicate=args.allow_duplicate,
                paths=args.path,
                require_path=True
            )
            if result.get('success') and add_to_db and (result.get('db_result') or {}).get('entry'):
                for note in write_notes(args.type, (result.get('db_result') or {}).get('entry'), args.scope):
                    print(note, file=sys.stderr)
                pile = unsorted_note(result.get('tree'))
                if pile:
                    print(pile, file=sys.stderr)

        # Cross-reference: append note to ticket if --ticket provided
        if args.ticket and result and result.get('success') and _append_note:
            try:
                # Infer target project from ticket ID prefix
                target = None
                if _infer_project:
                    target = _infer_project(args.ticket)
                snippet = args.content[:120] + ('...' if len(args.content) > 120 else '')
                dup = result.get('duplicate_existing')
                label = f"Memory already on file as {dup}" if dup else f"Memory entry ({args.type})"
                note_result = _append_note(args.ticket, f"{label}: {snippet}", target=target)
                result["ticket_note"] = note_result
            except Exception as e:
                result["ticket_note_error"] = str(e)
                print(f"WARNING ticket cross-reference to {args.ticket} failed: {e}", file=sys.stderr)

    if result:
        if result.get('success'):
            tree = result.get('tree') or {}
            for path in tree.get('linked', []):
                print(f"OK linked under {path}")
            superseded = (result.get('db_result') or {}).get('superseded') or args.supersedes
            for path in tree.get('inherited', []):
                print(f"OK linked under {path} (from {superseded})")
            existing = ((result.get('db_result') or {}).get('existing_id'))
            for path in tree.get('linked_existing', []):
                print(f"OK linked existing {existing} under {path}")
            for miss in tree.get('not_linked', []):
                print(f"NOT linked under {miss['path']}: identical memory {existing} is {miss['reason']}")
                if miss['reason'] == 'retired':
                    print(f'restore it with: simplex memory restore {existing} --reason "..."')
        cli_finish(result, ok=result.get('message') or 'Memory written successfully')


if __name__ == "__main__":
    main()
