#!/usr/bin/env python3
"""simplex agents - how subagents were used (SIMP-D1-079).

    simplex agents [--days N] [--ticket ID] [--session ID] [--refused] [--json]
        the launches the agent guard saw: time, agent type, the ticket named in the
        prompt, the model and effort the agent's definition file sets, and whether the
        launch went ahead or was refused, with a count per type.

Reads database/hooks.db (table agent_launches, written by agent_guard.py). Read-only.
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from .memory import hook_state
except ImportError:
    from memory import hook_state


def _rows(db_path, sql: str, params=()) -> list:
    """Rows of a read-only query; an absent database or table is an empty result."""
    if not Path(db_path).exists():
        return []
    con = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params)]
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


def launches(days: int = 7, ticket: str = None, session: str = None, refused: bool = False) -> list:
    where, params = ["created_at >= datetime('now', ?)"], [f"-{int(days)} days"]
    if ticket:      # the column holds every id the launch named, comma-joined
        where.append("(',' || ticket || ',') LIKE ?")
        params.append(f"%,{ticket},%")
    if session:
        where.append("session_id LIKE ?")
        params.append(session + "%")
    if refused:
        where.append("outcome = 'refused'")
    return _rows(
        hook_state.DB_PATH,
        "SELECT created_at, session_id, agent_type, ticket, model, effort, outcome, reason, "
        f"description FROM agent_launches WHERE {' AND '.join(where)} ORDER BY created_at, id",
        params)


def format_launches(rows: list, days: int) -> str:
    lines = [f"AGENT LAUNCHES: last {days} day(s), {len(rows)} row(s)"]
    if not rows:
        lines.append("(none recorded: the agent guard logs a launch when it sees one)")
        return "\n".join(lines)
    lines.append(f"{'time (UTC)':<17} {'type':<22} {'ticket':<14} {'model/effort':<13} "
                 f"{'outcome':<9} reason")
    for r in rows:
        setting = f"{r['model'] or '-'}/{r['effort'] or '-'}"
        named = (r["ticket"] or "-").split(",")
        ticket = named[0] + (f" +{len(named) - 1}" if len(named) > 1 else "")
        lines.append(f"{(r['created_at'] or '')[:16]:<17} {r['agent_type'][:22]:<22} "
                     f"{ticket:<14} {setting:<13} {r['outcome']:<9} {r['reason'] or ''}")
    counts = {}
    for r in rows:
        c = counts.setdefault(r["agent_type"], {"launched": 0, "refused": 0})
        c[r["outcome"]] = c.get(r["outcome"], 0) + 1
    parts = []
    for name in sorted(counts, key=lambda n: (-sum(counts[n].values()), n)):
        c = counts[name]
        part = f"{name} {c['launched']}"
        if c["refused"]:
            part += f" (+{c['refused']} refused)"
        parts.append(part)
    lines.append("By type: " + " · ".join(parts))
    return "\n".join(lines)


def _cmd_launches(args) -> int:
    rows = launches(args.days, args.ticket, args.session, args.refused)
    print(json.dumps(rows, indent=2) if args.json else format_launches(rows, args.days))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="simplex", description="How subagents were used (SIMP-D1-079).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("launches", prog="simplex agents",
                       help="the launches the agent guard saw")
    p.add_argument("--days", type=int, default=7, help="how far back to look (default 7)")
    p.add_argument("--ticket", help="only launches that named this ticket (alone or among others)")
    p.add_argument("--session", help="only this session (id or its first characters)")
    p.add_argument("--refused", action="store_true", help="only refused launches")
    p.add_argument("--json", action="store_true", help="machine-readable rows")
    p.set_defaults(func=_cmd_launches)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
