"""
Tool: ticket_list.py
Purpose: CLI to list and filter tickets from per-project ticket databases

Usage:
    python src/utils/agent_skills/tickets/ticket_list.py               # open tickets from active project
    python src/utils/agent_skills/tickets/ticket_list.py --all         # all statuses
    python src/utils/agent_skills/tickets/ticket_list.py --status done
    python src/utils/agent_skills/tickets/ticket_list.py --project myproject --priority high
    python src/utils/agent_skills/tickets/ticket_list.py --type bug --limit 20
    python src/utils/agent_skills/tickets/ticket_list.py --target other-project
    python src/utils/agent_skills/tickets/ticket_list.py --all-projects
    python src/utils/agent_skills/tickets/ticket_list.py --all --limit 0   # every row of a plain listing
    python src/utils/agent_skills/tickets/ticket_list.py --json            # machine output
    python src/utils/agent_skills/tickets/ticket_list.py --query "campfire" # LIKE search, title+description;
                                                                           # all statuses + unlimited by default
    python src/utils/agent_skills/tickets/ticket_list.py --next 10         # the 10 bugs to work next
    python src/utils/agent_skills/tickets/ticket_list.py --type consideration --subject placeholder-mobs
    python src/utils/agent_skills/tickets/ticket_list.py --subject mob-combat   # one group ("none" = ungrouped)
    python src/utils/agent_skills/tickets/ticket_list.py --epic PROJ-009        # tied to one epic ("none" = untied)
    python src/utils/agent_skills/tickets/ticket_list.py --size M               # one size track (SIMP-D1-200)
    python src/utils/agent_skills/tickets/ticket_list.py --fast --all           # fast builds still unchecked (SIMP-D1-208)
    python src/utils/agent_skills/tickets/ticket_list.py --group-by subject     # or: --group-by epic
    python src/utils/agent_skills/tickets/ticket_list.py --epics                # one row per epic

Order (every listing, SIMP-D2-155): priority critical -> high -> medium -> low,
oldest first within a priority. Bug work is taken in this order; `--next N` is
the explicit form — the first N OPEN bugs under it (N = 0: all of them), so
merged tickets and anything not open are skipped. A consideration
(SIMP-D2-157) is its own type, not a bug: it never enters the bug work order,
and `--type consideration --subject placeholder-<what>` is the list to revisit
when that placeholder is replaced.

Output:
    Formatted table to stdout; full JSON block only with --json.
    A truncation banner is printed as the FIRST line whenever the limit cut rows off.
    With --query, titles print unclipped and tickets whose match lives only in the
    description get a context line between the table and the count line.
    The Sz column ends in `/F` (`F` alone when unsized) on a ticket carrying a
    fast mark: code built fast and never checked (SIMP-D1-208).
    The Find column is open/total findings. A ticket whose status looks closed
    (parked, done, wont_fix, merged) while a finding on it is still open is
    never hidden: its Find cell ends in `!`, and every listing ends with an
    `!! OPEN FINDINGS behind a closed-looking status` line naming such tickets
    anywhere in the DB.
    Merged tickets are pointers: hidden from --all (a `+N merged` line says
    so) unless --include-merged; shown by --query and --status merged.
"""

import argparse
import json
import sys

from ticket_db import (list_tickets, list_tickets_all, group_tickets, epic_summary,
                       LIST_STATUSES, VALID_STATUSES, VALID_TYPES, VALID_PRIORITIES, VALID_SIZES)

ORDER_TEXT = "critical > high > medium > low, oldest first"
# A row under one of these reads as finished or handed over; an open finding there is flagged.
CLOSED_LOOKING = ('pending_user_verification', 'done', 'wont_fix', 'merged')
STATUS_SHORT = {'in_progress': 'prog', 'blocked': 'blk', 'pending_user_verification': 'pend',
                'wont_fix': 'wont'}


def format_table(tickets: list, clip_titles: bool = True) -> str:
    if not tickets:
        return "(no tickets)"

    headers = ['ID', 'Type', 'Status', 'Priority', 'Origin', 'UF', 'Sz', 'Find', 'Subject',
               'Project', 'Title']
    col_widths = [len(h) for h in headers]

    rows = []
    for t in tickets:
        # Titles are stored unsanitized; a newline would break the one-line-per-row
        # table, so collapse in both modes.
        title = t.get('title', '').replace('\n', ' ')
        if t.get('merged_into'):
            title = f"[-> {t['merged_into']}] {title}"
        # open/total findings (SIMP-D2-155); `!` = open findings behind a closed-looking status
        find = ''
        if t.get('findings_total'):
            find = f"{t.get('findings_open') or 0}/{t['findings_total']}"
            if t.get('findings_open') and t.get('status') in CLOSED_LOOKING:
                find += '!'
        row = [
            t.get('id', ''),
            t.get('ticket_type', ''),
            t.get('status', ''),
            t.get('priority', ''),
            # Origin shown so the user can spot-check guard coverage (SIMP-D2-063);
            # legacy rows have NULL.
            t.get('origin') or '',
            '*' if t.get('user_facing') else '',  # user-facing: closes on the user's checklist (SIMP-D2-080)
            # size track S/M/L (SIMP-D1-200); /F = a fast build, unchecked (SIMP-D1-208)
            '/'.join(x for x in (t.get('size'), 'F' if t.get('fast_base') else None) if x),
            find,
            t.get('subject') or '',
            t.get('project', ''),
            title[:60] if clip_titles else title,
        ]
        rows.append(row)
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(cell))

    def fmt_row(cells):
        return '  '.join(c.ljust(col_widths[i]) for i, c in enumerate(cells)).rstrip()

    separator = '  '.join('-' * w for w in col_widths)
    lines = [fmt_row(headers), separator]
    for row in rows:
        lines.append(fmt_row(row))
    return '\n'.join(lines)


def match_context(query: str, tickets: list) -> list:
    """One '  ID: ...snippet...' line per ticket whose match lives only in the
    description. Searches the RAW query (the SQL-escaped pattern would never
    match itself, e.g. a query containing a literal %)."""
    lines = []
    q = query.lower()
    for t in tickets:
        if q in t.get('title', '').lower():
            continue
        desc = t.get('description') or ''
        pos = desc.lower().find(q)
        if pos < 0:
            # SQLite LIKE matched but Python's find didn't (casefold divergence)
            # — the row's presence in the table is the answer; skip the snippet.
            continue
        start = max(0, pos - 60)
        end = min(len(desc), pos + len(q) + 60)
        snippet = desc[start:end].replace('\n', ' ')
        prefix = '...' if start > 0 else ''
        suffix = '...' if end < len(desc) else ''
        lines.append(f"  {t.get('id', '')}: {prefix}{snippet}{suffix}")
    return lines


def counts_text(counts: dict) -> str:
    """'6 open, 1 in_progress, 2 done' in status order."""
    return ', '.join(f"{counts[s]} {s}" for s in VALID_STATUSES if counts.get(s))


def findings_footer(summary: dict) -> list:
    """The never-hidden line: tickets anywhere in the DB whose status looks
    closed while a finding on them is still open."""
    stranded = (summary or {}).get('closed_looking') or []
    if not stranded:
        return []
    named = ', '.join(f"{r['id']} ({r['open']} open, {r['status']})" for r in stranded[:10])
    more = f", +{len(stranded) - 10} more" if len(stranded) > 10 else ''
    return [f"!! OPEN FINDINGS behind a closed-looking status: {named}{more} !!"]


def format_groups(result: dict, clip_titles: bool = True) -> str:
    """Grouped listing: a header line with the group's counts, then its rows."""
    by = result['by']
    blocks = []
    for g in result['groups']:
        name = g['key'] or f"(no {by})"
        if by == 'epic' and g['key']:
            name = f"{g['key']} {g.get('title', '')}".rstrip()
            if g.get('status'):
                name += f" [{g['status']}]"
        head = f"== {name} — {g['total']} ticket(s): {counts_text(g['counts'])}"
        if g['findings_open']:
            head += f"; {g['findings_open']} open finding(s)"
        blocks.append(f"{head} ==\n{format_table(g['tickets'], clip_titles=clip_titles)}")
    return '\n\n'.join(blocks) if blocks else "(no tickets)"


def format_epics(epics: list) -> str:
    if not epics:
        return "(no epics — tie tickets to one with ticket_update --id <ID> --epic <EPIC-ID>)"
    headers = ['Epic', 'Status', 'Linked'] + [STATUS_SHORT.get(s, s) for s in VALID_STATUSES] \
        + ['F.open', 'Title']
    rows = [[e['id'], e.get('status') or '?', str(e['linked'])]
            + [str(e['counts'].get(s, 0)) for s in VALID_STATUSES]
            + [str(e['findings_open']), (e.get('title') or '').replace('\n', ' ')[:60]]
            for e in epics]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]

    def fmt_row(cells):
        return '  '.join(c.ljust(widths[i]) for i, c in enumerate(cells)).rstrip()

    return '\n'.join([fmt_row(headers), '  '.join('-' * w for w in widths)]
                     + [fmt_row(r) for r in rows])


def _finish(result: dict, emit_json: bool) -> None:
    for line in findings_footer(result.get('findings_summary')):
        print(line)
    if emit_json:
        print()
        print(json.dumps(result, indent=2, default=str))


def main():
    parser = argparse.ArgumentParser(
        description='List tickets',
        epilog=f"Order of every listing: {ORDER_TEXT}. Bug work is taken in this order "
               f"(--next N).")
    parser.add_argument('--status', choices=LIST_STATUSES, help='Filter by status')
    parser.add_argument('--type', choices=VALID_TYPES, dest='ticket_type', help='Filter by type')
    parser.add_argument('--project', help='Filter by project')
    parser.add_argument('--priority', choices=VALID_PRIORITIES, help='Filter by priority')
    parser.add_argument('--limit', type=int, default=None,
                        help='Max results (default: 50, or unlimited with --query / --group-by; '
                             '0 = no limit)')
    parser.add_argument('--all', action='store_true', dest='show_all',
                        help='Show all statuses (not just open); merged tickets stay hidden '
                             'unless --include-merged')
    parser.add_argument('--query', default=None,
                        help='Case-insensitive substring search over title + description. '
                             'Searches all statuses and returns every match unless '
                             '--status / --limit are given explicitly.')
    parser.add_argument('--json', action='store_true', dest='emit_json',
                        help='Also print the full JSON result block (machine output)')
    parser.add_argument('--target', default=None,
                        help='Target project (routes to that project\'s ticket DB). '
                             'Defaults to active project.')
    parser.add_argument('--all-projects', action='store_true', dest='all_projects',
                        help='List tickets from ALL project databases')
    parser.add_argument('--subject', default=None,
                        help='Only tickets in this subject group (slug); "none" = ungrouped')
    parser.add_argument('--epic', default=None,
                        help='Only tickets tied to this epic (ticket ID); "none" = tied to no epic')
    parser.add_argument('--size', default=None, type=str.upper, choices=VALID_SIZES,
                        help='Only tickets of this size track (S, M or L; SIMP-D1-200)')
    parser.add_argument('--fast', action='store_true',
                        help='Only tickets carrying a fast mark: built fast, never checked '
                             '(SIMP-D1-208)')
    parser.add_argument('--include-merged', action='store_true', dest='include_merged',
                        help='With --all, also list merged tickets')
    parser.add_argument('--group-by', choices=['subject', 'epic'], default=None, dest='group_by',
                        help='Group the listing: one header per group with its counts by status '
                             'and open findings, then its rows (unlimited unless --limit)')
    parser.add_argument('--epics', action='store_true',
                        help='One row per epic: tickets tied to it by status, open findings')
    parser.add_argument('--next', type=int, default=None, dest='next_n', metavar='N',
                        help=f'The N open bugs to work next ({ORDER_TEXT}; 0 = all). '
                             f'--type picks another ticket type.')

    args = parser.parse_args()

    if args.epics:
        result = epic_summary(target=args.target, all_projects=args.all_projects)
        if not result.get('success'):
            print(f"ERROR {result.get('error')}")
            sys.exit(1)
        print(format_epics(result['epics']))
        print(f"\n{len(result['epics'])} epic(s)")
        _finish(result, args.emit_json)
        return

    if args.next_n is not None:
        if args.status or args.show_all or args.query or args.group_by:
            print("ERROR --next lists OPEN tickets in work order; it does not combine with "
                  "--status, --all, --query or --group-by")
            sys.exit(1)
        if args.next_n < 0:
            print("ERROR --next takes a count (0 = all)")
            sys.exit(1)

    # Query mode is a duplicate check: unless overridden explicitly, it searches
    # every status (a duplicate may be closed or merged) with no row cap.
    limit = args.limit if args.limit is not None else (0 if args.query or args.group_by else 50)
    show_all = args.show_all or (args.query is not None and args.status is None)
    ticket_type = args.ticket_type
    if args.next_n is not None:
        limit, ticket_type = args.next_n, args.ticket_type or 'bug'
    filters = dict(ticket_type=ticket_type, project=args.project, priority=args.priority,
                   query=args.query, subject=args.subject, epic=args.epic, size=args.size,
                   fast=args.fast)

    if args.group_by:
        result = group_tickets(args.group_by, status=args.status, show_all=show_all,
                               target=args.target, all_projects=args.all_projects, **filters)
        if not result.get('success'):
            print(f"ERROR {result.get('error')}")
            sys.exit(1)
        if limit > 0:  # an explicit --limit cuts rows, never groups
            left = limit
            for g in result['groups']:
                g['tickets'], left = g['tickets'][:left], max(0, left - len(g['tickets']))
            result['groups'] = [g for g in result['groups'] if g['tickets']]
            result['shown'] = sum(len(g['tickets']) for g in result['groups'])
            if result['shown'] < result['total']:
                print(f"!! TRUNCATED: showing {result['shown']} of {result['total']} - "
                      f"pass --limit N (0 = all); --json for machine output !!")
        print(format_groups(result, clip_titles=args.query is None))
        print(f"\n{result['shown']} of {result['total']} ticket(s) shown in "
              f"{len(result['groups'])} group(s) by {args.group_by}")
        _finish(result, args.emit_json)
        return

    include_merged = args.include_merged or args.query is not None
    if args.all_projects:
        result = list_tickets_all(status=args.status, limit=limit, show_all=show_all,
                                  include_merged=include_merged, **filters)
    else:
        result = list_tickets(status=args.status, limit=limit, show_all=show_all,
                              target=args.target, include_merged=include_merged, **filters)

    if not result.get('success'):
        print(f"ERROR {result.get('error')}")
        sys.exit(1)

    tickets = result.get('tickets', [])
    total = result.get('total', 0)

    if args.next_n is not None:
        # The cut is the request, not a truncation — no banner.
        print(f"NEXT {len(tickets)} of {total} open {ticket_type} ticket(s) — {ORDER_TEXT}")
    elif len(tickets) < total:
        print(f"!! TRUNCATED: showing {len(tickets)} of {total} - "
              f"pass --limit N (0 = all); --json for machine output !!")
    print(format_table(tickets, clip_titles=args.query is None))
    if args.query:
        for line in match_context(args.query, tickets):
            print(line)
    print(f"\n{len(tickets)} of {total} ticket(s) shown")
    if result.get('merged_hidden'):
        print(f"+{result['merged_hidden']} merged ticket(s) hidden — "
              f"--include-merged or --status merged")
    _finish(result, args.emit_json)


if __name__ == '__main__':
    main()
