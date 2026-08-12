"""
Tool: ticket_update.py
Purpose: CLI to update a ticket's status, priority, notes, title, or description

Usage:
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --status done
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-002 --priority high --note "Confirmed on v2"
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-003 --title "New title"
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-005 --target other-project --status done

Output:
    OK PROJ-001 updated
    { ... ticket JSON ... }
"""

import argparse
import sys

from ticket_db import update_ticket, append_note, get_ticket, VALID_STATUSES, VALID_PRIORITIES
try:
    from .._common import cli_finish
except ImportError:
    from _common import cli_finish  # ticket_db import above put agent_skills on sys.path


def main():
    parser = argparse.ArgumentParser(description='Update an existing ticket')
    parser.add_argument('--id', required=True, help='Ticket ID (e.g. PROJ-001)')
    parser.add_argument('--status', choices=VALID_STATUSES, help='New status')
    parser.add_argument('--priority', choices=VALID_PRIORITIES, help='New priority')
    parser.add_argument('--note', help='Text to append to notes (timestamped)')
    parser.add_argument('--title', help='New title')
    parser.add_argument('--description', help='New description')
    parser.add_argument('--user-confirmed', default=None, dest='user_confirmed',
                        help='Verbatim user statement confirming a guarded closure '
                             '(SIMP-D2-063). Required for --status done/wont_fix on '
                             'user-reported bugs; stored on the ticket as an audit '
                             'string. Only pass words the user actually said.')
    parser.add_argument('--target', default=None,
                        help='Target project (routes to that project\'s ticket DB). '
                             'When omitted, inferred from ticket ID prefix.')

    args = parser.parse_args()

    ticket_id = args.id.upper()

    # Append note first (separate operation to preserve append semantics)
    if args.note:
        note_result = append_note(ticket_id, args.note, target=args.target)
        if not note_result.get('success'):
            print(f"ERROR {note_result.get('error')}")
            sys.exit(1)

    # Collect field updates
    fields = {}
    if args.status:
        fields['status'] = args.status
    if args.priority:
        fields['priority'] = args.priority
    if args.title:
        fields['title'] = args.title
    if args.description:
        fields['description'] = args.description

    if fields:
        result = update_ticket(ticket_id, target=args.target,
                               user_confirmed=args.user_confirmed, **fields)
    elif args.note:
        # note-only update — re-read current state for output
        result = get_ticket(ticket_id, target=args.target)
        result['id'] = ticket_id
    else:
        print("ERROR No fields to update. Provide --status, --priority, --note, --title, or --description.")
        sys.exit(1)

    if result.get('success'):
        pass
    cli_finish(result, ok=f"{ticket_id} updated")


if __name__ == '__main__':
    main()
