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
    parser.add_argument('--user-facing', action='store_true', dest='user_facing',
                        help='Mark the ticket user-facing (SIMP-D2-080; set-only).')
    parser.add_argument('--checklist', default=None,
                        help='Path of the manual-test checklist for this ticket '
                             '(testing/<date>/NN-<date>_<slug>-manual-tests.md); required before '
                             'a user-facing ticket can park at pending_user_verification.')

    args = parser.parse_args()

    ticket_id = args.id.upper()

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
    if args.user_facing:
        fields['user_facing'] = True
    if args.checklist:
        fields['checklist'] = args.checklist

    if not fields and not args.note:
        print("ERROR No fields to update. Provide --status, --priority, --note, --title, "
              "--description, --user-facing, or --checklist.")
        sys.exit(1)

    # Field updates run FIRST so a closure-guard denial leaves the ticket
    # untouched — the note used to be appended before the guard could deny,
    # stranding a partial write on a rejected operation (SIMP-D2-071).
    if fields:
        result = update_ticket(ticket_id, target=args.target,
                               user_confirmed=args.user_confirmed, **fields)
        if not result.get('success'):
            cli_finish(result, ok="")
            return

    if args.note:
        note_result = append_note(ticket_id, args.note, target=args.target)
        if not note_result.get('success'):
            print(f"ERROR {note_result.get('error')}")
            sys.exit(1)
        # re-read so the printed ticket carries the note
        result = get_ticket(ticket_id, target=args.target)
        result['id'] = ticket_id

    cli_finish(result, ok=f"{ticket_id} updated")


if __name__ == '__main__':
    main()
