"""
Tool: Conversation History Reader
Purpose: Query and display conversation history from conversation_history.db

Reading a whole transcript is the expensive path (SIMP-D2-043). The default
`get-session` view is the stored header (first prompt, tickets touched, files
edited), the keyword list, the distiller summary when one exists, and an
OUTLINE — one line per user prompt with its sequence number and uuid prefix —
so the reader can drill into a spot instead of scanning everything:

Usage:
    conversation_read.py --action list-sessions [--limit N] [--search SLUG | --query "..."]
    conversation_read.py --action get-session --session-id UUID            # header + outline
    conversation_read.py --action get-session --session-id UUID --full     # everything (head+tail truncated)
    conversation_read.py --action get-session --session-id UUID --query "..." [--context N]
    conversation_read.py --action get-session --session-id UUID --around UUID-PREFIX [--before N --after N]
    conversation_read.py --action search --query "..." [--session-id UUID] [--role user|assistant]
                                          [--kind text|tool_use|tool_result] [--context N]
    conversation_read.py --action stats
    conversation_read.py --action recent [--hours N]

`--query` on get-session prints only the windows of --context messages around
each full-text hit inside that session (overlapping windows merge); `--around`
prints one window around a message. `list-sessions --query` ranks sessions by
keyword coverage (the same tokenizer memory recall uses) instead of slug LIKE.
Full transcripts are always stored untouched — these are views.

Dependencies:
    - conversation_db.py (local)
"""

import sys
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from conversation_db import (get_connection, get_session, list_sessions, get_session_messages,  # noqa: E402
                             search_messages, get_stats, rank_sessions_by_keywords,
                             session_keywords, find_message, get_message_window, is_harness_row)

FULL_HEAD_CHARS = 2500      # --full keeps this much of the start of a long message …
FULL_TAIL_CHARS = 2500      # … and this much of the end (the old view kept head only)
OUTLINE_CHARS = 120
DEFAULT_CONTEXT = 2


def _label(msg) -> str:
    """Role label; tool rows (SIMP-D2-073) show as TOOL_USE / TOOL_RESULT."""
    kind = msg['kind'] if 'kind' in msg.keys() else 'text'
    return kind.upper() if kind and kind != 'text' else msg['role'].upper()


def format_timestamp(iso_ts: str) -> str:
    """Format ISO timestamp to compact display form."""
    if not iso_ts:
        return "?"
    try:
        dt = datetime.fromisoformat(iso_ts.replace('Z', '+00:00'))
        return dt.strftime('%Y-%m-%d %H:%M')
    except (ValueError, AttributeError):
        return iso_ts[:16]


def format_time_only(iso_ts: str) -> str:
    """Format ISO timestamp to HH:MM:SS only."""
    if not iso_ts:
        return "?"
    try:
        dt = datetime.fromisoformat(iso_ts.replace('Z', '+00:00'))
        return dt.strftime('%H:%M:%S')
    except (ValueError, AttributeError):
        return iso_ts[11:19] if len(iso_ts) > 19 else iso_ts


def truncate_head_tail(content: str, head: int = FULL_HEAD_CHARS, tail: int = FULL_TAIL_CHARS) -> str:
    """Keep the start AND the end of a long message with an explicit omitted-
    middle marker (SIMP-D2-043; the old head-only cut lost every ending)."""
    if len(content) <= head + tail:
        return content
    omitted = len(content) - head - tail
    return f"{content[:head]}\n[... {omitted} chars omitted ...]\n{content[-tail:]}"


def _one_line(text: str, limit: int = OUTLINE_CHARS) -> str:
    flat = ' '.join((text or '').split())
    return flat if len(flat) <= limit else flat[:limit - 1] + '…'


def merge_windows(seqs, before: int, after: int, lo: int = 0, hi=None):
    """[(start, end)] windows around each sequence number, overlapping or
    touching ranges merged, clamped to [lo, hi]."""
    ranges = []
    for s in sorted(set(seqs)):
        start, end = max(lo, s - before), s + after
        if hi is not None:
            end = min(hi, end)
        if ranges and start <= ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], end))
        else:
            ranges.append((start, end))
    return ranges


def _print_message(msg, hit: bool = False, full: bool = False):
    role = _label(msg)
    ts = format_time_only(msg['timestamp'])
    seq = msg.get('sequence_num')
    mark = '*' if hit else ' '
    content = msg['content']
    if full:
        content = truncate_head_tail(content)
    print(f"{mark}[#{seq:04d} {msg['uuid'][:8]} {role} {ts}]")
    print(content)
    print()


def _session_banner(session):
    slug = session['slug'] or session['session_id'][:12]
    branch = session['git_branch'] or '?'
    first = format_timestamp(session['first_message_at'])
    last = format_timestamp(session['last_message_at'])
    print(f"=== Session: {slug} ===")
    print(f"ID:       {session['session_id']}")
    print(f"Branch:   {branch}")
    print(f"Period:   {first} -> {last} | Messages: {session['message_count']}")
    if session.get('header'):
        print(f"Header:   {session['header']}")
    kws = session_keywords(session)
    if kws:
        print(f"Keywords: {', '.join(kws)}")
    if session.get('summary'):
        print(f"\nSummary ({session.get('summary_source') or 'unknown'}):")
        print(session['summary'])
    print()


def action_list_sessions(args):
    """List sessions with metadata; --query ranks by keyword coverage."""
    conn = get_connection()
    if args.query:
        sessions = rank_sessions_by_keywords(conn, args.query, limit=args.limit)
    else:
        sessions = list_sessions(conn, limit=args.limit, search=args.search)
    conn.close()

    if not sessions:
        print("No sessions found.")
        return

    ranked = bool(args.query)
    head = f"{'MATCH':>5} " if ranked else ""
    print(f"{head}{'SLUG':<35} {'BRANCH':<24} {'PERIOD':<35} {'MSGS':>5}  HEADER")
    print("-" * 140)

    for s in sessions:
        slug = s['slug'] or s['session_id'][:12]
        branch = (s['git_branch'] or '')[:23]
        first = format_timestamp(s['first_message_at'])
        last = format_timestamp(s['last_message_at'])
        period = f"{first} -> {last}"
        count = s['message_count']
        header = _one_line(s.get('header') or '', 60)
        match = f"{s['match']:>5.2f} " if ranked else ""
        print(f"{match}{slug:<35} {branch:<24} {period:<35} {count:>5}  {header}")

    print(f"\n{len(sessions)} session(s) shown")


def _resolve_session(conn, ident: str):
    session = get_session(conn, ident)
    if session:
        return session
    sessions = list_sessions(conn, search=ident, limit=1)
    return sessions[0] if sessions else None


def action_get_session(args):
    """Header + outline by default; --full, --query, --around for detail."""
    if not args.session_id:
        print("ERROR: --session-id required")
        sys.exit(1)

    conn = get_connection()
    session = _resolve_session(conn, args.session_id)
    if not session:
        print(f"Session not found: {args.session_id}")
        conn.close()
        sys.exit(1)
    sid = session['session_id']
    _session_banner(session)

    if args.around:
        target = find_message(conn, args.around, session_id=sid)
        if not target:
            print(f"No unique message in this session matches uuid prefix '{args.around}'")
            conn.close()
            sys.exit(1)
        seq = target['sequence_num'] or 0
        print(f"## Window around #{seq:04d} {target['uuid'][:8]} (-{args.before}/+{args.after})\n")
        for msg in get_message_window(conn, sid, seq, args.before, args.after):
            _print_message(msg, hit=(msg['uuid'] == target['uuid']), full=True)
        conn.close()
        return

    if args.query:
        hits = search_messages(conn, args.query, session_id=sid, limit=args.limit, kind=args.kind)
        if not hits:
            print(f"No matches for \"{args.query}\" in this session.")
            conn.close()
            return
        hit_uuids = {h['uuid'] for h in hits}
        seqs = [h['sequence_num'] or 0 for h in hits]
        ctx = DEFAULT_CONTEXT if args.context is None else args.context
        windows = merge_windows(seqs, ctx, ctx)
        print(f"## {len(hits)} match(es) for \"{args.query}\" — {len(windows)} window(s), "
              f"±{ctx} messages; * marks a hit\n")
        for start, end in windows:
            print(f"--- #{start:04d}..#{end:04d}")
            for msg in get_message_window(conn, sid, start, 0, end - start):
                _print_message(msg, hit=(msg['uuid'] in hit_uuids), full=True)
        conn.close()
        return

    messages = get_session_messages(conn, sid)
    conn.close()

    if args.full:
        for msg in messages:
            _print_message(msg, full=True)
        return

    prompts = [m for m in messages if m['role'] == 'user' and (m.get('kind') or 'text') == 'text'
               and not is_harness_row(m['content'])]  # slash-command echoes etc. (SIMP-D2-084)
    print(f"## Outline — {len(prompts)} user prompt(s) of {len(messages)} messages. "
          f"Expand: --around <uuid-prefix>, filter: --query \"...\", everything: --full\n")
    for m in prompts:
        seq = m.get('sequence_num') or 0
        print(f"#{seq:04d}  {m['uuid'][:8]}  {format_time_only(m['timestamp'])}  {_one_line(m['content'])}")


def action_search(args):
    """Full-text search across messages, grouped by session (SIMP-D2-043)."""
    if not args.query:
        print("ERROR: --query required")
        sys.exit(1)

    conn = get_connection()
    results = search_messages(
        conn,
        query=args.query,
        session_id=args.session_id,
        role=args.role,
        limit=args.limit,
        kind=args.kind,
    )

    if not results:
        print(f"No results for: {args.query}")
        conn.close()
        return

    print(f"=== Search: \"{args.query}\" ({len(results)} results) ===\n")

    groups = {}
    order = []
    for msg in results:  # keep rank order; first hit decides the session order
        sid = msg['session_id']
        if sid not in groups:
            groups[sid] = []
            order.append(sid)
        groups[sid].append(msg)

    for sid in order:
        session = get_session(conn, sid) or {'session_id': sid, 'git_branch': '?',
                                              'first_message_at': '', 'header': ''}
        when = format_timestamp(session.get('first_message_at') or '')[:10]
        print(f"--- session {sid[:12]} [{session.get('git_branch') or '?'}] {when} — "
              f"{_one_line(session.get('header') or '(no header yet)', 100)}")
        for msg in groups[sid]:
            role = _label(msg)
            ts = format_timestamp(msg['timestamp'])
            seq = msg.get('sequence_num') or 0
            snippet = msg.get('snippet', msg['content'][:200])
            print(f"  [#{seq:04d} {msg['uuid'][:8]} {role} {ts}]  {snippet}")
            if args.context:
                for w in get_message_window(conn, sid, seq, args.context, args.context):
                    mark = '*' if w['uuid'] == msg['uuid'] else ' '
                    print(f"      {mark}#{w.get('sequence_num') or 0:04d} {_label(w):<11} "
                          f"{_one_line(w['content'], 160)}")
        print()
    conn.close()


def action_stats(args):
    """Show database statistics."""
    conn = get_connection()
    stats = get_stats(conn)
    conn.close()

    print("=== Conversation History Stats ===")
    print(f"Sessions:           {stats['total_sessions']}")
    print(f"Messages (total):   {stats['total_messages']}")
    print(f"  User:             {stats['user_messages']}")
    print(f"  Assistant:        {stats['assistant_messages']}")
    by_kind = stats.get('messages_by_kind') or {}
    if by_kind:
        print("  By kind:          " + ", ".join(f"{k}={v}" for k, v in sorted(by_kind.items())))
    print(f"Files ingested:     {stats['files_ingested']} session transcripts, "
          f"{stats.get('subagent_files_ingested', 0)} subagent transcripts")
    print(f"Earliest session:   {stats['earliest_session']}")
    print(f"Latest session:     {stats['latest_session']}")
    print(f"DB size:            {stats.get('db_size_mb', '?')} MB")

    # Token usage (SIMP-040) — coverage starts when capture shipped; older
    # sessions have content but no usage (source JSONL already cleaned up).
    tu = stats.get('token_usage', {})
    if tu.get('responses'):
        print()
        print("=== Token Usage (captured API responses) ===")
        print(f"Responses:          {tu['responses']:,}")
        print(f"Output tokens:      {tu['output_tokens']:,}")
        print(f"Input tokens:       {tu['input_tokens']:,}")
        print(f"Cache write:        {tu['cache_creation_tokens']:,}")
        print(f"Cache read:         {tu['cache_read_tokens']:,}")
        print(f"Total:              {tu['total_tokens']:,}")
        sub = tu.get('subagents') or {}
        if sub.get('responses'):
            share = 100 * sub['total_tokens'] / tu['total_tokens'] if tu['total_tokens'] else 0
            print(f"  Of it, subagents: {sub['total_tokens']:,} ({share:.1f}%) in {sub['responses']:,} responses "
                  f"by {sub['agents']:,} agent(s), captured from {(sub['earliest'] or '')[:10]}")
        if tu.get('uncounted_rows'):
            print(f"Not counted:        {tu['uncounted_rows']:,} stored rows that repeat a response "
                  f"(a response is written as several transcript records)")
        print(f"Coverage:           {tu['earliest']} -> {tu['latest']}")
        by_month = stats.get('token_usage_by_month', [])
        if by_month:
            print("Per month (total / output):")
            for m in by_month:
                print(f"  {m['month']}: {m['total_tokens']:,} / {m['output_tokens']:,}")
    else:
        print("Token usage:        none captured yet (run conversation_ingest.py --force to backfill)")


def action_recent(args):
    """Show messages from the last N hours."""
    hours = args.hours or 24
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%SZ')

    conn = get_connection()
    cursor = conn.execute('''
        SELECT m.*, s.slug FROM messages m
        JOIN sessions s ON m.session_id = s.session_id
        WHERE m.timestamp >= ?
        ORDER BY m.timestamp DESC
        LIMIT ?
    ''', (cutoff, args.limit))
    messages = [dict(row) for row in cursor.fetchall()]
    conn.close()

    if not messages:
        print(f"No messages in the last {hours} hours.")
        return

    print(f"=== Last {hours} hours ({len(messages)} messages) ===\n")

    for msg in reversed(messages):
        role = msg['role'].upper()
        ts = format_time_only(msg['timestamp'])
        slug = msg.get('slug', msg['session_id'][:12])
        content = msg['content']
        if len(content) > 300:
            content = content[:300] + "..."

        print(f"[{role} {ts}] {slug}")
        print(f"  {content}")
        print()


def build_parser():
    parser = argparse.ArgumentParser(description='Query conversation history')
    parser.add_argument('--action', required=True,
                        choices=['list-sessions', 'get-session', 'search', 'stats', 'recent'],
                        help='Action to perform')
    parser.add_argument('--session-id', help='Session UUID or slug')
    parser.add_argument('--query', help='Search query (search; get-session windows; list-sessions ranking)')
    parser.add_argument('--role', choices=['user', 'assistant'], help='Filter by role')
    parser.add_argument('--kind', choices=['text', 'tool_use', 'tool_result'],
                        help='Filter search to text rows or tool rows (SIMP-D2-073)')
    parser.add_argument('--limit', type=int, default=50, help='Max results')
    parser.add_argument('--search', help='Search sessions by slug (list-sessions)')
    parser.add_argument('--hours', type=int, default=24, help='Hours for recent action')
    parser.add_argument('--full', action='store_true',
                        help='get-session: print every message (head+tail truncated) instead of the outline')
    parser.add_argument('--context', type=int, default=None,
                        help=f'Messages of context around each hit (get-session --query, default '
                             f'{DEFAULT_CONTEXT}; search: windows only when given)')
    parser.add_argument('--around', metavar='UUID-PREFIX',
                        help='get-session: print one window around this message')
    parser.add_argument('--before', type=int, default=3, help='Messages before --around target')
    parser.add_argument('--after', type=int, default=3, help='Messages after --around target')
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    actions = {
        'list-sessions': action_list_sessions,
        'get-session': action_get_session,
        'search': action_search,
        'stats': action_stats,
        'recent': action_recent,
    }
    actions[args.action](args)


if __name__ == "__main__":
    main()
