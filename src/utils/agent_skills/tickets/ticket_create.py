"""
Tool: ticket_create.py
Purpose: CLI to create a new ticket in the per-project ticket database

Usage:
    python src/utils/agent_skills/tickets/ticket_create.py \
        --type bug \
        --title "Canvas flickers on resize" \
        --project myproject \
        --priority high \
        --description "Observed during gameplay: canvas redraws incorrectly after window resize." \
        --how-discovered "Spotted during debug session" \
        --target other-project
    python src/utils/agent_skills/tickets/ticket_create.py --type bug --origin agent_found \
        --title "..." --subject mob-combat --epic PROJ-L1-009     # group slug + epic ticket
    python src/utils/agent_skills/tickets/ticket_create.py --type bug --origin agent_found \
        --split-from PROJ-L1-001 --title "..."    # an ENTIRELY NEW bug found while working 001
    python src/utils/agent_skills/tickets/ticket_create.py --type consideration \
        --subject placeholder-mobs --title "..."  # seen on placeholder content; not worked until it is replaced
    python src/utils/agent_skills/tickets/ticket_create.py --type task --size M --title "..."
    python src/utils/agent_skills/tickets/ticket_create.py --type feature --fast 3f9c2ab --title "..."

Output:
    OK PROJ-001 created
    { ... ticket JSON ... }
"""

import argparse
import sys

from ticket_db import (create_ticket, find_similar_tickets, consideration_subject_error,
                       VALID_TYPES, VALID_PRIORITIES, VALID_ORIGINS, VALID_SIZES)
try:
    from .._common import cli_finish
except ImportError:
    from _common import cli_finish  # ticket_db import above put agent_skills on sys.path


def main():
    parser = argparse.ArgumentParser(description='Create a new ticket')
    parser.add_argument('--type', required=True, choices=VALID_TYPES, dest='ticket_type',
                        help='Ticket type. consideration (SIMP-D2-157) = a problem seen on '
                             'placeholder content that may still apply once real content '
                             'replaces it: needs --subject, and is not worked until then.')
    parser.add_argument('--title', required=True, help='Short summary')
    parser.add_argument('--description', default='', help='Full description')
    parser.add_argument('--project', default=None,
                        help='Project name (metadata field only — it does NOT choose the '
                             'database; --target does). Defaults to the routed project '
                             '(target/active); on the brain DB the stored value is "global", '
                             'which is memory-scope wording, not a ticket target.')
    parser.add_argument('--priority', default='medium', choices=VALID_PRIORITIES,
                        help='Priority level')
    parser.add_argument('--how-discovered', default='manually logged',
                        dest='how_discovered',
                        help='Context for how this was found')
    parser.add_argument('--origin', default=None, choices=VALID_ORIGINS,
                        help='Who surfaced this. REQUIRED for --type bug (SIMP-D2-063): '
                             'user_report tickets get the closure guard — done/wont_fix '
                             'then require the user\'s confirmation.')
    parser.add_argument('--split-from', default=None, dest='split_from',
                        help='Ticket that was being worked when this ENTIRELY NEW bug was '
                             'found (SIMP-D2-155). Something that is part of that ticket\'s '
                             'own work is not a new ticket: ticket_update --id X --finding. '
                             'Inherits X\'s subject and epic unless --subject/--epic are '
                             'given; read by the protocol-gate reframe check.')
    parser.add_argument('--subject', default=None,
                        help='Group slug for related tickets, e.g. mob-combat '
                             '(a-z, 0-9, dashes). REQUIRED for --type consideration: the '
                             'placeholder content it depends on, e.g. placeholder-mobs.')
    parser.add_argument('--epic', default=None,
                        help='ID of the ticket in the same DB that acts as this one\'s epic.')
    parser.add_argument('--size', default=None, type=str.upper, choices=VALID_SIZES,
                        help='size track for delegated work (S small, M normal, L large); '
                             'picks the agent variants (SIMP-D1-200)')
    parser.add_argument('--fast', default=None, metavar='SHA',
                        help='fast mark (SIMP-D1-208): the commit this fast build\'s unchecked '
                             'code starts from (7 to 40 hex characters). While it is set, '
                             'done is denied and size S is refused.')
    parser.add_argument('--target', default=None,
                        help='Target project (routes to that project\'s ticket DB). '
                             'Defaults to active project in projects.yaml.')
    parser.add_argument('--user-facing', action='store_true', dest='user_facing',
                        help='The change alters something the user runs, reads or sees '
                             '(SIMP-D2-080): the ticket then ships with a checkbox checklist '
                             '(simplex checklist new) and closes only on the user\'s marks. '
                             'Set-only.')

    args = parser.parse_args()

    # Origin is captured at creation time — the moment the answer is known and
    # the user's words are in context (SIMP-D2-063).
    if args.ticket_type == 'bug' and not args.origin:
        print("ERROR --origin is required for bug tickets: who surfaced this? "
              f"One of: {VALID_ORIGINS}. user_report engages the closure guard "
              "(the ticket cannot be closed without the user's confirmation).")
        sys.exit(1)
    # A consideration waits on a placeholder being replaced; without the
    # subject naming it, nothing would bring it back then (SIMP-D2-157).
    if args.ticket_type == 'consideration' and not (args.subject or '').strip():
        print(f"ERROR {consideration_subject_error()}")
        sys.exit(1)

    # Duplicate warning (SIMP-D2-071): near-identical titles already in the
    # routed DB are printed before creation. Warn only, never block — the
    # agent decides; SIMP-D2-068 was a verbatim duplicate nobody caught.
    similar = find_similar_tickets(args.title, target=args.target)
    if similar:
        print("WARN possible duplicate(s) of this title — creation proceeds, "
              "consider updating the existing ticket instead:")
        for s in similar:
            print(f"  {s['id']}  [{s['status']}]  {s['title']}  (similarity {s['score']:.2f})")

    # The new-bug test (SIMP-D2-155, user decision 2026-10-07). Advisory only:
    # creation proceeds and the agent decides — with the test in view.
    parent = args.split_from.upper() if args.split_from else None
    if parent:
        print(f"NOTE --split-from {parent}: a new ticket is for an ENTIRELY NEW bug found "
              f"while working {parent} — it is recorded and not worked right away. If this is "
              f"part of {parent}'s own work (a side measurement, a neighbouring case, a limit "
              f"of the fix), it is a finding on that ticket instead: "
              f"ticket_update.py --id {parent} --finding \"...\"")

    result = create_ticket(
        ticket_type=args.ticket_type,
        title=args.title,
        description=args.description,
        project=args.project,
        how_discovered=args.how_discovered,
        priority=args.priority,
        target=args.target,
        origin=args.origin,
        split_from=parent,
        user_facing=args.user_facing,
        subject=args.subject,
        epic=args.epic,
        size=args.size,
        fast=args.fast,
    )
    if result.get('inherited'):
        print(f"NOTE inherited from {parent}: "
              + ", ".join(f"{k} {v}" for k, v in result['inherited'].items())
              + " — override with --subject / --epic")

    cli_finish(result, ok=f"{result.get('id')} created" if result.get('success') else "")


if __name__ == '__main__':
    main()
