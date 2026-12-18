"""
Tool: Memory Audit Store & CLI (SIMP-D2-285)
Purpose: Per-session Memory Audit toggle, live unreviewed backlog tally,
         on-demand backlog draining (`next`), permanent review tracking in
         hooks.db (`memory_audit_reviews`), and recall_log diagnostics (`last`).

Import budget: strictly lightweight (stdlib + hook_state + memory_db + _common).
NEVER imports memory_tree, embed_memory, fastembed, or numpy, because
protocol_gate.py imports this module on every prompt.

Usage:
    simplex memory audit on [--session ID] [--scope SCOPE] [--json]
    simplex memory audit off [--session ID] [--json]
    simplex memory audit status [--session ID] [--scope SCOPE] [--json]
    simplex memory audit tally [--scope SCOPE] [--json]
    simplex memory audit next [N] [--scope SCOPE] [--all-scopes] [--sort oldest|newest|importance|unsorted] [--json]
    simplex memory audit review <ID...> --action <keep|retire|move|set-importance|miss|ticket> [--note "..."] [--session ID] [--json]
    simplex memory audit last [--session ID] [--limit N] [--json]

Exit codes: 0 ok, 1 refused/error, 2 usage.
"""

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from .._common import connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import connect_db

try:
    from . import hook_state, memory_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hook_state
    import memory_db

AUDIT_ACTIONS = ("keep", "retire", "move", "set-importance", "miss", "ticket")
_SORT_CHOICES = ("oldest", "newest", "importance", "unsorted")
_TOGGLE_RE = re.compile(r"^(memory\s+audit\s+(on|off))(?:\s*:\s*(.*))?$", re.IGNORECASE)
_EVENT_WINDOW_SECONDS = 5


def parse_toggle_command(prompt: str) -> Optional[Tuple[bool, str]]:
    """Parse a line-1 chat toggle command ('memory audit on|off[: <rest>]').

    Inspects ONLY the first non-empty line of `prompt`. Case-insensitive, except
    that ALL CAPS commands ('MEMORY AUDIT ON' / 'MEMORY AUDIT OFF') return None
    (same discipline as protocol_gate.match_mode). Rejects ordinary prose like
    'memory audit on the tree is broken'. Returns (enabled_bool, remainder) or None.
    """
    lines = (prompt or "").strip().splitlines()
    if not lines:
        return None
    raw = lines[0].strip()
    m = _TOGGLE_RE.match(raw)
    if not m:
        return None
    if m.group(1).isupper():
        return None
    enabled = m.group(2).lower() == "on"
    first_rest = (m.group(3) or "").strip()
    tail = "\n".join(lines[1:]).strip()
    if first_rest and tail:
        remainder = f"{first_rest}\n{tail}"
    else:
        remainder = first_rest or tail
    return (enabled, remainder)


def _open_ro(path: Path) -> sqlite3.Connection:
    """Open a SQLite file strictly read-only (never creates or migrates)."""
    conn = connect_db(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _normalize_scope(raw_scope) -> str:
    s = (raw_scope or "").strip() if isinstance(raw_scope, str) else ""
    if not s or s == "global":
        return memory_db.BRAIN_SCOPE
    return s


def _legacy_reviewed_ids(reviewed: set) -> set:
    """Integer forms of any legacy (non-text) ids present in `reviewed`."""
    legacy = set()
    for rid in reviewed:
        s = str(rid).strip()
        if "-M-" not in s.upper():
            s_num = s[1:].strip() if s.startswith("#") else s
            if s_num.isascii() and s_num.isdigit():
                legacy.add(int(s_num))
    return legacy


def _is_entry_reviewed(eid: str, old_id, reviewed: set, legacy_reviewed: set) -> bool:
    if eid in reviewed:
        return True
    if old_id is not None and old_id in legacy_reviewed:
        return True
    if legacy_reviewed and eid.isascii() and eid.isdigit() and int(eid) in legacy_reviewed:
        return True
    return False


def _table_columns(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def unreviewed_tally(scope: str = "auto") -> Dict[str, Any]:
    """Read-only active vs reviewed/unreviewed counts across existing memory
    stores and hooks.db. Never creates or migrates any database."""
    if scope in (None, "", "auto"):
        resolved = memory_db._session_scope("auto")
    else:
        resolved = memory_db._store_scope(scope)

    reviewed = hook_state.reviewed_entry_ids()
    legacy_reviewed = _legacy_reviewed_ids(reviewed)
    split = memory_db.layout() == memory_db.SPLIT
    files = memory_db.store_files(existing_only=True)

    seen: Dict[str, Tuple[str, bool]] = {}
    for path in files:
        try:
            conn = _open_ro(path)
        except (sqlite3.Error, OSError):
            if split:
                continue
            raise
        try:
            cols = _table_columns(conn, "memory_entries")
            if "id" not in cols or "is_active" not in cols:
                continue
            scope_expr = "scope" if "scope" in cols else f"'{memory_db.BRAIN_SCOPE}' AS scope"
            old_expr = "old_id" if "old_id" in cols else "NULL AS old_id"
            where = "is_active = 1"
            if "expires_at" in cols:
                where += " AND (expires_at IS NULL OR expires_at > datetime('now'))"
            rows = conn.execute(
                f"SELECT id, {scope_expr}, {old_expr} FROM memory_entries WHERE {where}"
            ).fetchall()
        except sqlite3.Error:
            if split:
                continue
            raise
        finally:
            conn.close()

        for row in rows:
            eid = str(row["id"])
            if eid in seen:
                continue
            escope = _normalize_scope(row["scope"])
            is_rev = _is_entry_reviewed(eid, row["old_id"], reviewed, legacy_reviewed)
            seen[eid] = (escope, is_rev)

    total_active = len(seen)
    total_reviewed = sum(1 for _, is_rev in seen.values() if is_rev)
    total_unreviewed = total_active - total_reviewed

    scope_flags = [
        is_rev for escope, is_rev in seen.values()
        if resolved == "*" or escope == resolved
    ]
    scope_active = len(scope_flags)
    scope_reviewed = sum(1 for is_rev in scope_flags if is_rev)
    scope_unreviewed = scope_active - scope_reviewed

    return {
        "scope": resolved,
        "scope_active": scope_active,
        "scope_unreviewed": scope_unreviewed,
        "scope_reviewed": scope_reviewed,
        "total_active": total_active,
        "total_unreviewed": total_unreviewed,
        "total_reviewed": total_reviewed,
    }


def format_footer_line(tally: Optional[Dict[str, Any]]) -> str:
    """Format the canonical Memory Audit footer status line."""
    if tally is None:
        return "memory audit: ON (tally unavailable)"
    return (
        f"memory audit: ON ("
        f"{tally['scope_unreviewed']}/{tally['scope_active']} {tally['scope']}, "
        f"{tally['total_unreviewed']}/{tally['total_active']} total unreviewed)"
    )


def _parse_tags(raw) -> List[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw]
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except (TypeError, ValueError):
        pass
    return [str(raw)]


def _parse_json_list(raw) -> list:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def _parse_ts(text: Any) -> Optional[datetime]:
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _stores_for_scopes(filter_scopes: Optional[List[str]]) -> List[Path]:
    """Existing store files to read for `filter_scopes`, without creating any DB."""
    if memory_db.layout() == memory_db.COMBINED:
        path = Path(memory_db.DB_PATH)
        return [path] if memory_db._store_exists(path) else []
    if filter_scopes is None:
        return memory_db.store_files(existing_only=True)
    files: List[Path] = []
    for s in filter_scopes:
        try:
            p = memory_db.store_path(s)
        except ValueError:
            continue
        if memory_db._store_exists(p) and p not in files:
            files.append(p)
    return files


def next_unreviewed(
    limit: int = 10,
    scope: Optional[str] = None,
    all_scopes: bool = False,
    sort: str = "oldest",
) -> Dict[str, Any]:
    """Read-only selection of active, non-expired, unreviewed memories across
    existing stores with their active tree node paths."""
    if sort not in _SORT_CHOICES:
        raise ValueError(f"invalid sort {sort!r}; expected one of {', '.join(_SORT_CHOICES)}")

    if all_scopes or scope == "*":
        filter_scopes: Optional[List[str]] = None
    elif scope is not None and scope not in ("", "auto"):
        filter_scopes = [memory_db._store_scope(scope)]
    else:
        vs = memory_db.visible_scopes("auto")
        filter_scopes = list(vs) if vs is not None else None

    reviewed = hook_state.reviewed_entry_ids()
    legacy_reviewed = _legacy_reviewed_ids(reviewed)
    split = memory_db.layout() == memory_db.SPLIT
    files = _stores_for_scopes(filter_scopes)

    seen_ids = set()
    selected: List[Dict[str, Any]] = []

    for path in files:
        try:
            conn = _open_ro(path)
        except (sqlite3.Error, OSError):
            if split:
                continue
            raise
        try:
            cols = _table_columns(conn, "memory_entries")
            if "id" not in cols or "is_active" not in cols:
                continue

            groups_by_entry: Dict[str, List[str]] = {}
            tree_tables = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' "
                "AND name IN ('memory_nodes', 'memory_node_links')"
            ).fetchone()[0]
            if tree_tables == 2:
                for lr in conn.execute(
                    "SELECT l.entry_id, n.path "
                    "FROM memory_node_links l "
                    "JOIN memory_nodes n ON n.id = l.node_id "
                    "WHERE n.is_active = 1"
                ).fetchall():
                    groups_by_entry.setdefault(str(lr[0]), []).append(lr[1])

            select_cols = [
                "id",
                "scope" if "scope" in cols else f"'{memory_db.BRAIN_SCOPE}' AS scope",
                "type" if "type" in cols else "'fact' AS type",
                "importance" if "importance" in cols else "5 AS importance",
                "content" if "content" in cols else "'' AS content",
                "created_at" if "created_at" in cols else "NULL AS created_at",
                "authored_at" if "authored_at" in cols else "NULL AS authored_at",
                "access_count" if "access_count" in cols else "0 AS access_count",
                "tags" if "tags" in cols else "NULL AS tags",
                "old_id" if "old_id" in cols else "NULL AS old_id",
            ]
            where = "is_active = 1"
            if "expires_at" in cols:
                where += " AND (expires_at IS NULL OR expires_at > datetime('now'))"
            rows = conn.execute(
                f"SELECT {', '.join(select_cols)} FROM memory_entries WHERE {where}"
            ).fetchall()
        except sqlite3.Error:
            if split:
                continue
            raise
        finally:
            conn.close()

        for row in rows:
            eid = str(row["id"])
            if eid in seen_ids:
                continue
            escope = _normalize_scope(row["scope"])
            if filter_scopes is not None and escope not in filter_scopes:
                continue
            if _is_entry_reviewed(eid, row["old_id"], reviewed, legacy_reviewed):
                continue
            seen_ids.add(eid)
            groups = sorted(set(groups_by_entry.get(eid, []))) or ["unfiled"]
            selected.append({
                "id": eid,
                "scope": escope,
                "type": row["type"],
                "importance": row["importance"],
                "groups": groups,
                "content": row["content"],
                "created_at": row["created_at"],
                "authored_at": row["authored_at"],
                "access_count": row["access_count"] if row["access_count"] is not None else 0,
                "tags": _parse_tags(row["tags"]),
            })

    if sort == "oldest":
        selected.sort(key=lambda e: (e["authored_at"] or e["created_at"] or "", e["id"]))
    elif sort == "newest":
        selected.sort(key=lambda e: (e["authored_at"] or e["created_at"] or "", e["id"]), reverse=True)
    elif sort == "importance":
        selected.sort(key=lambda e: (-int(e["importance"] or 0), e["authored_at"] or e["created_at"] or "", e["id"]))
    elif sort == "unsorted":
        def _is_unsorted(e: Dict[str, Any]) -> int:
            g = e["groups"]
            unfiled = (not g) or (g == ["unfiled"]) or all(p.endswith("/unsorted") for p in g)
            return 0 if unfiled else 1
        selected.sort(key=lambda e: (_is_unsorted(e), e["authored_at"] or e["created_at"] or "", e["id"]))

    tally_scope = "auto" if scope in (None, "", "*") else scope
    tally = unreviewed_tally(tally_scope)
    page = selected[:limit]
    return {
        "success": True,
        "entries": page,
        "count": len(page),
        "total_matching_unreviewed": len(selected),
        "scopes": filter_scopes,
        "tally": tally,
    }


def last_recalls(session_id: str, limit: int = 1) -> List[Dict[str, Any]]:
    """Read up to `limit` newest recall_log rows for `session_id` from hooks.db
    (read-only, never creates or migrates), enriched with the closest
    memory_recall invocation hook_events row (+/-5 s) and reviewed status."""
    sid = hook_state._clean_session(session_id or "")
    if not sid or limit < 1:
        return []
    conn = hook_state._open_read_only()
    if conn is None:
        return []
    conn.row_factory = sqlite3.Row
    try:
        try:
            rows = conn.execute(
                "SELECT * FROM recall_log WHERE session_id = ? "
                "ORDER BY created_at DESC, id DESC LIMIT ?",
                (sid, int(limit)),
            ).fetchall()
        except sqlite3.Error:
            return []

        if not rows:
            return []

        reviewed = hook_state.reviewed_entry_ids()
        legacy_reviewed = _legacy_reviewed_ids(reviewed)
        out: List[Dict[str, Any]] = []
        for row in rows:
            rdict = dict(row)
            situation_terms = _parse_json_list(rdict.get("situation_terms"))
            lit_nodes = _parse_json_list(rdict.get("lit_nodes"))
            injected = _parse_json_list(rdict.get("injected"))

            outcome = None
            reason = None
            created_at = rdict.get("created_at")
            if created_at:
                try:
                    events = conn.execute(
                        "SELECT outcome, reason, created_at FROM hook_events "
                        "WHERE hook = 'memory_recall' AND check_name = 'invocation' "
                        "AND session_id = ? "
                        "AND created_at BETWEEN datetime(?, ?) AND datetime(?, ?)",
                        (
                            sid,
                            created_at,
                            f"-{_EVENT_WINDOW_SECONDS} seconds",
                            created_at,
                            f"+{_EVENT_WINDOW_SECONDS} seconds",
                        ),
                    ).fetchall()
                except sqlite3.Error:
                    events = []
                if events:
                    row_ts = _parse_ts(created_at)
                    if row_ts is not None:
                        best = min(
                            events,
                            key=lambda e: abs(((_parse_ts(e["created_at"]) or row_ts) - row_ts).total_seconds()),
                        )
                    else:
                        best = events[0]
                    outcome = best["outcome"]
                    reason = best["reason"]

            reviewed_map = {
                str(eid): _is_entry_reviewed(str(eid), None, reviewed, legacy_reviewed)
                for eid in injected
            }
            out.append({
                "id": rdict.get("id"),
                "session_id": rdict.get("session_id"),
                "prompt_excerpt": rdict.get("prompt_excerpt"),
                "transcript_path": rdict.get("transcript_path"),
                "scope": rdict.get("scope"),
                "created_at": created_at,
                "situation_terms": situation_terms,
                "lit_nodes": lit_nodes,
                "injected": injected,
                "outcome": outcome,
                "reason": reason,
                "reviewed_map": reviewed_map,
            })
        return out
    finally:
        conn.close()


def _resolve_recall_session(raw: str) -> Tuple[Optional[str], Optional[str]]:
    """Resolve a session id or unique prefix against hooks.db recall_log (read-only)."""
    key = hook_state._clean_session(raw or "")
    if not key:
        return None, "empty session id"
    conn = hook_state._open_read_only()
    if conn is None:
        return key, None
    try:
        try:
            matches = [
                r[0] for r in conn.execute(
                    "SELECT DISTINCT session_id FROM recall_log "
                    "WHERE substr(session_id, 1, ?) = ?",
                    (len(key), key),
                ).fetchall()
            ]
        except sqlite3.Error:
            return key, None
    finally:
        conn.close()
    if key in matches:
        return key, None
    if len(matches) == 1:
        return matches[0], None
    if len(matches) > 1:
        return None, f"session prefix '{key}' is ambiguous: {', '.join(sorted(matches))}"
    return key, None


def _fail(message: str, as_json: bool) -> int:
    if as_json:
        print(json.dumps({"success": False, "error": message}))
    else:
        print(f"ERROR {message}")
    return 1


def _resolve_cli_session(explicit: Optional[str]) -> Optional[str]:
    if explicit is not None:
        cleaned = hook_state._clean_session(explicit)
        return cleaned or None
    return hook_state.current_session_id()


def _cmd_on(args) -> int:
    sid = _resolve_cli_session(args.session)
    if not sid:
        return _fail(
            "no session: pass --session (CLAUDE_CODE_SESSION_ID, ANTIGRAVITY_CONVERSATION_ID, "
            "and HERMES_SESSION_ID are not set)",
            args.json,
        )
    try:
        tally = unreviewed_tally(args.scope or "auto")
    except ValueError as e:
        return _fail(str(e), args.json)
    except Exception:
        tally = None
    if not hook_state.set_memory_audit(sid, True, by="cli"):
        return _fail("could not write memory audit state to hooks.db", args.json)
    footer = format_footer_line(tally)
    if args.json:
        print(json.dumps({
            "success": True,
            "session_id": sid,
            "enabled": True,
            "by": "cli",
            "tally": tally,
            "footer": footer,
        }, default=str))
    else:
        print(f"OK memory audit ON for session {sid[:12]} — {footer}")
    return 0


def _cmd_off(args) -> int:
    sid = _resolve_cli_session(args.session)
    if not sid:
        return _fail(
            "no session: pass --session (CLAUDE_CODE_SESSION_ID, ANTIGRAVITY_CONVERSATION_ID, "
            "and HERMES_SESSION_ID are not set)",
            args.json,
        )
    if not hook_state.set_memory_audit(sid, False, by="cli"):
        return _fail("could not write memory audit state to hooks.db", args.json)
    if args.json:
        print(json.dumps({
            "success": True,
            "session_id": sid,
            "enabled": False,
            "by": "cli",
        }, default=str))
    else:
        print(f"OK memory audit OFF for session {sid[:12]}")
    return 0


def _cmd_status(args) -> int:
    sid = _resolve_cli_session(args.session)
    try:
        tally = unreviewed_tally(args.scope or "auto")
    except ValueError as e:
        return _fail(str(e), args.json)

    if not sid:
        if args.json:
            print(json.dumps({
                "success": True,
                "session_id": None,
                "enabled": False,
                "set_at": None,
                "by": None,
                "tally": tally,
            }, default=str))
        else:
            print("session: none (OFF)")
            print(
                f"tally: {tally['scope_unreviewed']}/{tally['scope_active']} {tally['scope']}, "
                f"{tally['total_unreviewed']}/{tally['total_active']} total unreviewed"
            )
        return 0

    state = hook_state.get_memory_audit(sid)
    enabled = bool(state.get("enabled"))
    if args.json:
        print(json.dumps({
            "success": True,
            "session_id": sid,
            "enabled": enabled,
            "set_at": state.get("set_at"),
            "by": state.get("by"),
            "tally": tally,
            "footer": format_footer_line(tally) if enabled else None,
        }, default=str))
    else:
        label = "ON" if enabled else "OFF"
        parts = []
        if state.get("set_at"):
            parts.append(f"set_at={state['set_at']}")
        if state.get("by"):
            parts.append(f"by={state['by']}")
        meta = f" ({', '.join(parts)})" if parts else ""
        print(f"session: {sid[:12]} ({label}){meta}")
        print(
            f"tally: {tally['scope_unreviewed']}/{tally['scope_active']} {tally['scope']}, "
            f"{tally['total_unreviewed']}/{tally['total_active']} total unreviewed"
        )
    return 0


def _cmd_tally(args) -> int:
    try:
        tally = unreviewed_tally(args.scope or "auto")
    except ValueError as e:
        return _fail(str(e), args.json)
    footer = format_footer_line(tally)
    if args.json:
        print(json.dumps({"success": True, **tally, "footer": footer}, default=str))
    else:
        print(
            f"scope ({tally['scope']}): {tally['scope_unreviewed']} unreviewed / "
            f"{tally['scope_active']} active ({tally['scope_reviewed']} reviewed)"
        )
        print(
            f"total: {tally['total_unreviewed']} unreviewed / "
            f"{tally['total_active']} active ({tally['total_reviewed']} reviewed)"
        )
        print(footer)
    return 0


def _cmd_next(args) -> int:
    if args.limit < 1:
        print("error: N must be >= 1", file=sys.stderr)
        return 2
    try:
        res = next_unreviewed(
            limit=args.limit,
            scope=args.scope,
            all_scopes=args.all_scopes,
            sort=args.sort,
        )
    except ValueError as e:
        return _fail(str(e), args.json)
    if args.json:
        print(json.dumps(res, default=str))
        return 0
    t = res["tally"]
    print(
        f"Unreviewed: {t['scope_unreviewed']}/{t['scope_active']} {t['scope']}, "
        f"{t['total_unreviewed']}/{t['total_active']} total "
        f"(showing {res['count']} of {res['total_matching_unreviewed']} matching)"
    )
    for entry in res["entries"]:
        groups = ", ".join(entry["groups"])
        when = (entry["authored_at"] or entry["created_at"] or "")[:10] or "-"
        snippet = " ".join((entry["content"] or "").split())
        print(
            f"  {entry['id']}  [{entry['scope']}]  {entry['type']}  "
            f"imp={entry['importance']}  {when}  ({groups})"
        )
        print(f"    {snippet}")
    return 0


def _cmd_review(args) -> int:
    has_stores = bool(memory_db.store_files(existing_only=True))
    resolved_ids: List[str] = []
    missing: List[str] = []
    for raw in args.ids:
        rid = memory_db.resolve_id(raw) if has_stores else None
        if rid is None:
            missing.append(raw)
        elif rid not in resolved_ids:
            resolved_ids.append(rid)
    if missing:
        msg = f"memory entry not found: {', '.join(missing)}"
        if args.json:
            print(json.dumps({"success": False, "error": msg, "missing": missing}))
        else:
            print(f"ERROR {msg}")
        return 1

    sid = _resolve_cli_session(args.session)
    for rid in resolved_ids:
        if not hook_state.record_audit_review(rid, args.action, note=args.note, session_id=sid):
            return _fail(f"could not record audit review for {rid} in hooks.db", args.json)

    tally = unreviewed_tally("auto")
    if args.json:
        print(json.dumps({
            "success": True,
            "reviewed_ids": resolved_ids,
            "action": args.action,
            "note": (args.note or "").strip() or None,
            "session_id": sid,
            "tally": tally,
        }, default=str))
    else:
        print(
            f"OK reviewed {len(resolved_ids)} entry(ies) (action={args.action}) — "
            f"{tally['scope_unreviewed']}/{tally['scope_active']} {tally['scope']}, "
            f"{tally['total_unreviewed']}/{tally['total_active']} total unreviewed"
        )
    return 0


def _format_terms(terms: list) -> str:
    if not terms:
        return "(none)"
    parts = []
    for item in terms:
        if isinstance(item, list) and item:
            if len(item) >= 3:
                parts.append(f"{item[0]}({item[1]},{item[2]})")
            elif len(item) == 2:
                parts.append(f"{item[0]}({item[1]})")
            else:
                parts.append(str(item[0]))
        else:
            parts.append(str(item))
    return ", ".join(parts)


def _format_lit_nodes(nodes: list) -> str:
    if not nodes:
        return "(none)"
    parts = []
    for item in nodes:
        if isinstance(item, list) and len(item) >= 2:
            parts.append(f"{item[0]}={item[1]}")
        elif isinstance(item, list) and item:
            parts.append(str(item[0]))
        else:
            parts.append(str(item))
    return ", ".join(parts)


def _cmd_last(args) -> int:
    if args.limit < 1:
        print("error: --limit must be >= 1", file=sys.stderr)
        return 2
    if args.session is not None:
        sid, err = _resolve_recall_session(args.session)
        if err:
            return _fail(err, args.json)
    else:
        sid = hook_state.current_session_id()
        if not sid:
            return _fail(
                "no session: pass --session (CLAUDE_CODE_SESSION_ID, ANTIGRAVITY_CONVERSATION_ID, "
                "and HERMES_SESSION_ID are not set)",
                args.json,
            )

    recalls = last_recalls(sid, limit=args.limit)
    if args.json:
        print(json.dumps({
            "success": True,
            "session_id": sid,
            "recalls": recalls,
            "count": len(recalls),
        }, default=str))
        return 0

    if not recalls:
        print(f"No recall_log rows found for session {sid[:12]}")
        return 0

    for rec in recalls:
        prompt = " ".join((rec["prompt_excerpt"] or "").split())
        print(
            f"recall_log #{rec['id']}  {rec['created_at']}  "
            f"scope={rec['scope'] or '-'}  session={(rec['session_id'] or '')[:12]}"
        )
        print(f"  prompt: {prompt}")
        print(f"  situation_terms: {_format_terms(rec['situation_terms'])}")
        print(f"  lit_nodes: {_format_lit_nodes(rec['lit_nodes'])}")
        if rec["injected"]:
            inj_parts = [
                f"{eid} [{'reviewed' if rec['reviewed_map'].get(str(eid)) else 'unreviewed'}]"
                for eid in rec["injected"]
            ]
            print(f"  injected: {', '.join(inj_parts)}")
        else:
            print("  injected: (none)")
        if rec["outcome"] is not None or rec["reason"] is not None:
            verdict = f"{rec['outcome'] or '-'}"
            if rec["reason"]:
                verdict += f" — {rec['reason']}"
            print(f"  verdict: {verdict}")
        else:
            print("  verdict: (no matching hook_events row)")
    return 0


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print the result as JSON")

    ap = argparse.ArgumentParser(
        description="Memory Audit: per-session toggle, unreviewed backlog tally, "
                    "on-demand backlog draining, review tracking, and recall diagnostics (SIMP-D2-285)"
    )
    sub = ap.add_subparsers(dest="command")

    p_on = sub.add_parser("on", parents=[common], help="enable Memory Audit for this session")
    p_on.add_argument("--session", help="session id (default: auto-detected from CLI environment)")
    p_on.add_argument("--scope", help="scope for tally (default: auto)")

    p_off = sub.add_parser("off", parents=[common], help="disable Memory Audit for this session")
    p_off.add_argument("--session", help="session id (default: auto-detected from CLI environment)")

    p_status = sub.add_parser("status", parents=[common], help="show Memory Audit toggle status and live tally")
    p_status.add_argument("--session", help="session id (default: auto-detected from CLI environment)")
    p_status.add_argument("--scope", help="scope for tally (default: auto)")

    p_tally = sub.add_parser("tally", parents=[common], help="show live unreviewed memory counts")
    p_tally.add_argument("--scope", help="scope for tally (default: auto)")

    p_next = sub.add_parser("next", parents=[common], help="show next N unreviewed active memories")
    p_next.add_argument("limit", nargs="?", type=int, default=10, metavar="N",
                        help="maximum entries to show (default: 10)")
    p_next.add_argument("--scope", help="limit to a single scope (default: visible scopes)")
    p_next.add_argument("--all-scopes", action="store_true", help="include memories from all scopes")
    p_next.add_argument("--sort", choices=_SORT_CHOICES, default="oldest",
                        help="sort order (default: oldest)")

    p_review = sub.add_parser("review", parents=[common], help="mark one or more memories as reviewed")
    p_review.add_argument("ids", nargs="+", metavar="ID",
                          help="memory entry id(s) to mark reviewed")
    p_review.add_argument("--action", required=True, choices=AUDIT_ACTIONS,
                          help="audit action taken")
    p_review.add_argument("--note", default=None, help="optional audit note")
    p_review.add_argument("--session", help="session id (optional; default: auto-detected if set)")

    p_last = sub.add_parser("last", parents=[common], help="inspect recent recall_log diagnostics")
    p_last.add_argument("--session", help="session id or unique prefix (default: auto-detected)")
    p_last.add_argument("--limit", type=int, default=1, metavar="N",
                        help="number of recent recall_log rows (default: 1)")

    args = ap.parse_args(argv)
    if args.command is None:
        ap.print_usage(sys.stderr)
        print("error: a subcommand is required (on, off, status, tally, next, review, last)",
              file=sys.stderr)
        return 2

    handlers = {
        "on": _cmd_on,
        "off": _cmd_off,
        "status": _cmd_status,
        "tally": _cmd_tally,
        "next": _cmd_next,
        "review": _cmd_review,
        "last": _cmd_last,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
