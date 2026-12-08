#!/usr/bin/env python3
"""simplex agents, simplex cost - how subagents were used and what the work cost (SIMP-D1-079).

    simplex agents [--days N] [--ticket ID] [--session ID] [--refused] [--json]
        the launches the agent guard saw: time, agent type, the ticket named in the
        prompt, the model and effort the agent's definition file sets, and whether the
        launch went ahead or was refused, with a count per type.

    simplex cost [--since YYYY-MM-DD] [--json]
        tokens per session, split into the main session and its subagents
        (default: the last 7 days).
    simplex cost --session ID [--since YYYY-MM-DD] [--json]
        one session: the main session and each of its subagents.
    simplex cost --ticket ID [--since YYYY-MM-DD] [--json]
        one ticket: the tokens of the subagents whose brief names it first (exact), and
        the main-session tokens of every session that mentions it (an upper bound: a
        session's whole cost, whatever else it worked on).

Tokens are input + cache write + cache read + output, counted once per API response.
`agents` reads database/hooks.db (table agent_launches, written by agent_guard.py);
`cost` reads database/conversation_history.db (table message_usage, written by the
ingester). Both open their database read-only: neither creates nor changes one.
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from .memory import hook_state
    from .conversation import conversation_db
except ImportError:
    from memory import hook_state
    from conversation import conversation_db
try:
    from ._common import connect_db
except ImportError:
    from _common import connect_db

COST_DEFAULT_DAYS = 7


def _rows(db_path, sql: str, params=()) -> list:
    """Rows of a read-only query; an absent database or table is an empty result."""
    if not Path(db_path).exists():
        return []
    con = connect_db(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True)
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
    lines.append(f"{'time (UTC)':<17} {'type':<34} {'ticket':<14} {'model/effort':<13} "
                 f"{'outcome':<9} reason")
    for r in rows:
        setting = f"{r['model'] or '-'}/{r['effort'] or '-'}"
        named = (r["ticket"] or "-").split(",")
        ticket = named[0] + (f" +{len(named) - 1}" if len(named) > 1 else "")
        lines.append(f"{(r['created_at'] or '')[:16]:<17} {r['agent_type'][:34]:<34} "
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


# ---------------------------------------------------------------- simplex cost

_SUMS = ("COUNT(*) AS responses, " + ", ".join(
    f"COALESCE(SUM({c}), 0) AS {c}" for c in conversation_db.USAGE_COLUMNS)
    + f", COALESCE(SUM({conversation_db.USAGE_TOTAL_SQL}), 0) AS total_tokens")


def _usage(sql: str, params=()) -> list:
    """Rows of a read-only query on conversation_history.db; an absent database
    is an empty result. Never opened through conversation_db.get_connection(),
    which creates the file and applies migrations."""
    path = Path(conversation_db.DB_PATH)
    if not path.exists():
        return []
    con = connect_db(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params)]
    finally:
        con.close()


def usage_not_ready():
    """Why the cost cannot be read from this database, or None. A database last
    written before the token measure has no per-response count; the ingest adds
    it, and the schema version moves only once the migration has finished."""
    if not Path(conversation_db.DB_PATH).exists():
        return None  # nothing recorded: the reports come out empty
    if _usage("PRAGMA user_version")[0]["user_version"] >= conversation_db.USAGE_IDENTITY_VERSION:
        return None
    return ("this conversation_history.db was last written before the token measure and has "
            "no per-response count yet. Run `simplex history ingest` once, then ask again.")


def cost_by_session(since: str) -> dict:
    total = conversation_db.USAGE_TOTAL_SQL
    rows = _usage(f"""
        SELECT session_id, MIN(timestamp) AS first_at, COUNT(*) AS responses,
               COALESCE(SUM(CASE WHEN agent_id IS NULL THEN {total} ELSE 0 END), 0) AS main_tokens,
               COALESCE(SUM(CASE WHEN agent_id IS NOT NULL THEN {total} ELSE 0 END), 0) AS subagent_tokens,
               COALESCE(SUM({total}), 0) AS total_tokens
        FROM message_usage WHERE counted = 1 AND timestamp >= ?
        GROUP BY session_id ORDER BY first_at, session_id""", (since,))
    return {"since": since, "sessions": rows,
            "main_tokens": sum(r["main_tokens"] for r in rows),
            "subagent_tokens": sum(r["subagent_tokens"] for r in rows),
            "total_tokens": sum(r["total_tokens"] for r in rows)}


def resolve_session(ref: str) -> list:
    """Session ids a reference names: a slug, a full id or the first characters of one."""
    by_slug = _usage("SELECT session_id FROM sessions WHERE slug = ?", (ref,))
    if by_slug:
        return [r["session_id"] for r in by_slug]
    like = ref.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return [r["session_id"] for r in _usage(
        "SELECT DISTINCT session_id FROM message_usage WHERE session_id LIKE ? ESCAPE '\\' "
        "ORDER BY session_id", (like,))]


def cost_of_session(session_id: str, since: str = None) -> dict:
    when, params = ("", ()) if not since else (" AND timestamp >= ?", (since,))
    rows = _usage(f"""
        SELECT agent_id, MAX(agent_type) AS agent_type, MAX(ticket) AS ticket,
               MIN(timestamp) AS first_at, {_SUMS}
        FROM message_usage WHERE counted = 1 AND session_id = ?{when}
        GROUP BY agent_id ORDER BY (agent_id IS NOT NULL), first_at""", (session_id,) + params)
    return {"session_id": session_id, "since": since, "rows": rows,
            "total_tokens": sum(r["total_tokens"] for r in rows),
            "subagent_tokens": sum(r["total_tokens"] for r in rows if r["agent_id"])}


def cost_of_ticket(ticket: str, since: str = None) -> dict:
    when, params = ("", ()) if not since else (" AND timestamp >= ?", (since,))
    agents = _usage(f"""
        SELECT COALESCE(agent_type, '(type not recorded)') AS agent_type,
               COUNT(DISTINCT agent_id) AS agents, {_SUMS}
        FROM message_usage WHERE counted = 1 AND ticket = ?{when}
        GROUP BY 1 ORDER BY total_tokens DESC, 1""", (ticket,) + params)
    # A quoted FTS phrase: the tokenizer splits the id at its hyphens, so the
    # phrase is the id's parts in order and SIMP-D1-07 does not match SIMP-D1-079.
    phrase = '"' + ticket.replace('"', '""') + '"'
    mentioning = [r["session_id"] for r in _usage(
        "SELECT DISTINCT m.session_id FROM messages m JOIN messages_fts f ON m.rowid = f.rowid "
        "WHERE messages_fts MATCH ?", (phrase,))]
    sessions = []
    for i in range(0, len(mentioning), 500):
        chunk = mentioning[i:i + 500]
        sessions.extend(_usage(f"""
            SELECT session_id, MIN(timestamp) AS first_at, {_SUMS}
            FROM message_usage WHERE counted = 1 AND agent_id IS NULL{when}
              AND session_id IN ({",".join("?" * len(chunk))})
            GROUP BY session_id""", params + tuple(chunk)))
    sessions.sort(key=lambda r: (r["first_at"] or "", r["session_id"]))
    return {"ticket": ticket, "since": since, "agents": agents, "sessions": sessions,
            "subagent_tokens": sum(r["total_tokens"] for r in agents),
            "main_tokens_upper_bound": sum(r["total_tokens"] for r in sessions)}


def _when(ts: str) -> str:
    return (ts or "")[:16].replace("T", " ")


def _share(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "0.0%"


COST_FOOT = "Tokens are input + cache write + cache read + output, counted once per API response."


def format_by_session(report: dict) -> str:
    rows = report["sessions"]
    lines = [f"TOKEN COST: usage since {report['since']}, {len(rows)} session(s)"]
    if not rows:
        lines.append("(no token usage recorded in that time)")
        return "\n".join(lines)
    lines.append(f"{'session':<13} {'first (UTC)':<17} {'responses':>9} {'main':>15} "
                 f"{'subagents':>14} {'total':>15}")
    for r in rows:
        lines.append(f"{r['session_id'][:12]:<13} {_when(r['first_at']):<17} {r['responses']:>9,} "
                     f"{r['main_tokens']:>15,} {r['subagent_tokens']:>14,} {r['total_tokens']:>15,}")
    lines.append(f"Total: {report['total_tokens']:,} tokens: main {report['main_tokens']:,}, "
                 f"subagents {report['subagent_tokens']:,} "
                 f"({_share(report['subagent_tokens'], report['total_tokens'])})")
    lines.append(COST_FOOT)
    return "\n".join(lines)


def format_session(report: dict) -> str:
    rows = report["rows"]
    lines = [f"TOKEN COST: session {report['session_id']}"
             + (f", usage since {report['since']}" if report["since"] else "")]
    if not rows:
        lines.append("(no token usage recorded for it" + (" in that time)" if report["since"] else ")"))
        return "\n".join(lines)
    # who: the agent type (34, as simplex agents shows it) and the first 9 of its id (SIMP-D1-200)
    head = (f"{'who':<44} {'ticket':<14} {'responses':>9} {'input':>11} {'cache write':>13} "
            f"{'cache read':>15} {'output':>11} {'total':>15}")
    lines.append(head)

    def line(who, ticket, r):
        return (f"{who[:44]:<44} {ticket:<14} {r['responses']:>9,} {r['input_tokens']:>11,} "
                f"{r['cache_creation_tokens']:>13,} {r['cache_read_tokens']:>15,} "
                f"{r['output_tokens']:>11,} {r['total_tokens']:>15,}")
    for r in rows:
        who = "main session" if not r["agent_id"] else \
            f"{(r['agent_type'] or '(type not recorded)')[:34]} {r['agent_id'][:9]}"
        lines.append(line(who, r["ticket"] or "-", r))
    keys = ("responses", "total_tokens") + conversation_db.USAGE_COLUMNS
    lines.append(line("Total", "", {k: sum(r[k] for r in rows) for k in keys}))
    agents = sum(1 for r in rows if r["agent_id"])
    lines.append(f"Subagents: {agents} agent(s), {report['subagent_tokens']:,} tokens, "
                 f"{_share(report['subagent_tokens'], report['total_tokens'])} of the session")
    lines.append(COST_FOOT)
    return "\n".join(lines)


def format_ticket(report: dict) -> str:
    title = f"TOKEN COST: ticket {report['ticket']}"
    if report["since"]:
        title += f", usage since {report['since']}"
    agents, sessions = report["agents"], report["sessions"]
    lines = [title,
             f"Subagents whose brief names it first (exact): {sum(r['agents'] for r in agents)} "
             f"agent(s), {report['subagent_tokens']:,} tokens"]
    for r in agents:
        lines.append(f"  {r['agent_type'][:34]:<34} {r['agents']:>3} agent(s) {r['responses']:>7,} responses "
                     f"{r['total_tokens']:>15,}")
    lines.append(f"Main sessions that mention it (upper bound: each session's whole main cost, "
                 f"whatever else it worked on): {len(sessions)} session(s), "
                 f"{report['main_tokens_upper_bound']:,} tokens")
    for r in sessions:
        lines.append(f"  {r['session_id'][:12]:<13} {_when(r['first_at']):<17} {r['responses']:>7,} responses "
                     f"{r['total_tokens']:>15,}")
    lines.append(COST_FOOT)
    return "\n".join(lines)


def _cmd_cost(args) -> int:
    not_ready = usage_not_ready()
    if not_ready:
        print(f"ERROR: {not_ready}", file=sys.stderr)
        return 1
    if args.session:
        found = resolve_session(args.session)
        if len(found) != 1:
            print(f"ERROR: {args.session!r} names {len(found)} sessions with token usage"
                  + (": " + ", ".join(s[:12] for s in found[:10]) if found else "")
                  + ". Give a slug or the first characters of one session id "
                    "(simplex cost lists them).", file=sys.stderr)
            return 1
        report = cost_of_session(found[0], args.since)
        text = format_session
    elif args.ticket:
        report = cost_of_ticket(args.ticket.upper(), args.since)
        text = format_ticket
    else:
        since = args.since or (datetime.now(timezone.utc)
                               - timedelta(days=COST_DEFAULT_DAYS)).strftime("%Y-%m-%d")
        report = cost_by_session(since)
        text = format_by_session
    print(json.dumps(report, indent=2) if args.json else text(report))
    return 0


def _date(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a date like 2026-10-13")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="simplex", description="How subagents were used and what the work cost (SIMP-D1-079).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("launches", prog="simplex agents",
                       help="the launches the agent guard saw")
    p.add_argument("--days", type=int, default=7, help="how far back to look (default 7)")
    p.add_argument("--ticket", help="only launches that named this ticket (alone or among others)")
    p.add_argument("--session", help="only this session (id or its first characters)")
    p.add_argument("--refused", action="store_true", help="only refused launches")
    p.add_argument("--json", action="store_true", help="machine-readable rows")
    p.set_defaults(func=_cmd_launches)
    c = sub.add_parser("cost", prog="simplex cost",
                       help="tokens per session, split main and subagents; or one session; or one ticket")
    which = c.add_mutually_exclusive_group()
    which.add_argument("--session", help="one session: its slug, its id or the first characters of the id")
    which.add_argument("--ticket", help="one ticket: its subagents (exact) and the sessions that "
                                        "mention it (upper bound)")
    c.add_argument("--since", type=_date,
                   help=f"count usage from this date, YYYY-MM-DD (default for the list of sessions: "
                        f"{COST_DEFAULT_DAYS} days ago; with --session or --ticket: everything)")
    c.add_argument("--json", action="store_true", help="machine-readable report")
    c.set_defaults(func=_cmd_cost)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
