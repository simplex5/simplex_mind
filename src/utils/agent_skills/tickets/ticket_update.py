"""
Tool: ticket_update.py
Purpose: CLI to update a ticket's status, priority, notes, title, description,
         subject / epic, size (SIMP-D1-200), fast mark (SIMP-D1-208), type
         (SIMP-D2-157), and its findings (SIMP-D2-155)

Usage:
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --status done
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-002 --priority high --note "Confirmed on v2"
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-003 --title "New title"
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-005 --target other-project --status done
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --subject mob-combat --epic PROJ-009
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --size L    # none clears
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --fast 3f9c2ab  # none clears
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --type consideration \
        --subject placeholder-mobs     # re-type; a user-reported bug also needs --user-confirmed

    # A finding made while working PROJ-001 goes ON PROJ-001 (repeat --finding for several)
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 \
        --finding "Chase also stalls on slopes" --found-by reviewer
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --resolve-finding 1 --as fixed
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --resolve-finding 2 3 \
        --as accepted_limit --finding-note "Slopes over 40 degrees still stall"
    python src/utils/agent_skills/tickets/ticket_update.py --id PROJ-001 --promote-finding 4

Order inside one call: findings are added, then resolved, then promoted, then
the field updates run (so `--resolve-finding 1 --as fixed --status done` works
in one call), then --note. Each finding step prints its own OK line and stays
recorded even when a later step is denied — a finding is never lost. A
closure-guard denial still leaves status / priority / title / type / note
untouched. A re-type appends the note `Re-typed <old> -> <new>` itself; --fast
appends `Fast build: unchecked since <sha>` or `Fast mark cleared (was <sha>)`.

Output:
    OK PROJ-001 updated
    { ... ticket JSON ... }
"""

import argparse
import sys

from ticket_db import (update_ticket, append_note, get_ticket, add_finding, resolve_finding,
                       promote_finding, VALID_STATUSES, VALID_PRIORITIES, VALID_TYPES,
                       VALID_SIZES, RESOLVE_STATES)
try:
    from .._common import cli_finish
except ImportError:
    from _common import cli_finish  # ticket_db import above put agent_skills on sys.path


def _finding_number(raw: str) -> int:
    """'2' or 'F2' -> 2."""
    return int(str(raw).strip().lstrip('Ff'))


def _size(raw: str) -> str:
    """'m' -> 'M'; '' or 'none' -> '' (clears the size)."""
    text = str(raw).strip()
    return '' if text.lower() in ('', 'none') else text.upper()


def _fail(result: dict) -> None:
    print(f"ERROR {result.get('error', 'Unknown error')}")
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description='Update an existing ticket')
    parser.add_argument('--id', required=True, help='Ticket ID (e.g. PROJ-001)')
    parser.add_argument('--status', choices=VALID_STATUSES, help='New status')
    parser.add_argument('--priority', choices=VALID_PRIORITIES, help='New priority')
    parser.add_argument('--type', choices=VALID_TYPES, default=None, dest='ticket_type',
                        help='Re-type the ticket (SIMP-D2-157). To consideration: it needs a '
                             'subject (its own or --subject in this call). A user-reported bug '
                             'leaves bug only with --user-confirmed. Refused on a merged '
                             'ticket. Appends the note "Re-typed <old> -> <new>".')
    parser.add_argument('--note', help='Text to append to notes (timestamped)')
    parser.add_argument('--title', help='New title')
    parser.add_argument('--description', help='New description')
    parser.add_argument('--user-confirmed', default=None, dest='user_confirmed',
                        help='Verbatim user statement confirming a guarded closure '
                             '(SIMP-D2-063). Required for --status done/wont_fix on '
                             'user-reported bugs, and for re-typing one away from bug '
                             '(--type); stored on the ticket as an audit string. Only '
                             'pass words the user actually said.')
    parser.add_argument('--target', default=None,
                        help='Target project (routes to that project\'s ticket DB). '
                             'When omitted, inferred from ticket ID prefix.')
    parser.add_argument('--user-facing', action='store_true', dest='user_facing',
                        help='Mark the ticket user-facing (SIMP-D2-080; set-only).')
    parser.add_argument('--checklist', default=None,
                        help='Path of the manual-test checklist for this ticket '
                             '(testing/<date>/NN-<date>_<slug>-manual-tests.md); required before '
                             'a user-facing ticket can park at pending_user_verification.')
    parser.add_argument('--subject', default=None,
                        help='Group slug for related tickets, e.g. mob-combat; "" or none '
                             'clears (not on a consideration — it keeps its placeholder).')
    parser.add_argument('--epic', default=None,
                        help='ID of the ticket in the same DB that acts as this one\'s epic; '
                             '"" or none clears.')
    parser.add_argument('--size', default=None, type=_size, choices=VALID_SIZES + [''],
                        metavar='{S,M,L}',
                        help='size track for delegated work (S small, M normal, L large); '
                             'picks the agent variants; "" or none clears (SIMP-D1-200)')
    parser.add_argument('--fast', default=None, metavar='SHA',
                        help='fast mark (SIMP-D1-208): the commit this fast build\'s unchecked '
                             'code starts from (7 to 40 hex characters). While it is set, '
                             '--status done is denied and size S is refused; harden at M or L '
                             '(review, fix), then "" or none clears it. Appends a note.')
    parser.add_argument('--finding', action='append', default=[], metavar='TEXT',
                        help='Record something found while working this ticket (SIMP-D2-155); '
                             'repeatable. It starts open and holds the ticket open (closure '
                             'guard rule 3) until resolved or promoted.')
    parser.add_argument('--found-by', default=None, dest='found_by', metavar='ROLE',
                        help='Who found the --finding(s): implementer, reviewer, verifier, '
                             'user, orchestrator, ...')
    parser.add_argument('--resolve-finding', nargs='+', type=_finding_number, default=[],
                        dest='resolve_finding', metavar='N',
                        help='Finding number(s) to resolve (2 or F2); needs --as.')
    parser.add_argument('--as', choices=RESOLVE_STATES, default=None, dest='resolve_as',
                        help='Outcome for --resolve-finding. accepted_limit = a known limit the '
                             'user is told about; open = reopen. accepted_limit and wont_fix '
                             'need --finding-note.')
    parser.add_argument('--finding-note', default=None, dest='finding_note', metavar='TEXT',
                        help='Why the finding got its outcome (kept on the finding).')
    parser.add_argument('--promote-finding', nargs='+', type=_finding_number, default=[],
                        dest='promote_finding', metavar='N',
                        help='Finding number(s) that turned out to be an ENTIRELY NEW bug: each '
                             'becomes its own open ticket (agent_found — user_report when '
                             'the finding was --found-by user — split from this one, same '
                             'subject and epic) and is marked moved. The new ticket is a '
                             'record — it is not worked right away.')

    args = parser.parse_args()

    ticket_id = args.id.upper()

    # Collect field updates
    fields = {}
    if args.status:
        fields['status'] = args.status
    if args.priority:
        fields['priority'] = args.priority
    if args.ticket_type:
        fields['ticket_type'] = args.ticket_type
    if args.title:
        fields['title'] = args.title
    if args.description:
        fields['description'] = args.description
    if args.user_facing:
        fields['user_facing'] = True
    if args.checklist:
        fields['checklist'] = args.checklist
    if args.subject is not None:
        fields['subject'] = args.subject
    if args.epic is not None:
        fields['epic'] = args.epic
    if args.size is not None:
        fields['size'] = args.size
    if args.fast is not None:
        fields['fast_base'] = args.fast

    if bool(args.resolve_finding) != bool(args.resolve_as):
        print("ERROR --resolve-finding and --as go together: "
              f"--resolve-finding N --as <{'|'.join(RESOLVE_STATES)}>")
        sys.exit(1)
    if args.found_by and not args.finding:
        print("ERROR --found-by describes a --finding; none was given")
        sys.exit(1)
    if args.finding_note and not args.resolve_finding:
        print("ERROR --finding-note describes a --resolve-finding; none was given")
        sys.exit(1)

    finding_ops = bool(args.finding or args.resolve_finding or args.promote_finding)
    if not fields and not args.note and not finding_ops:
        print("ERROR No fields to update. Provide --status, --priority, --type, --note, "
              "--title, --description, --user-facing, --checklist, --subject, --epic, --size, "
              "--fast, --finding, --resolve-finding or --promote-finding.")
        sys.exit(1)

    # Findings run FIRST and each stands on its own: what was found stays
    # recorded whatever the closure guard says about the status afterwards.
    for text in args.finding:
        res = add_finding(ticket_id, text, found_by=args.found_by, target=args.target)
        if not res.get('success'):
            _fail(res)
        print(f"OK {ticket_id} finding F{res['seq']} added (open)")
        if res.get('warning'):
            print(f"WARN {res['warning']}")
    for seq in args.resolve_finding:
        res = resolve_finding(ticket_id, seq, args.resolve_as, note=args.finding_note,
                              target=args.target)
        if not res.get('success'):
            _fail(res)
        print(f"OK {ticket_id} finding F{seq} {res['was']} -> {res['state']}")
    for seq in args.promote_finding:
        res = promote_finding(ticket_id, seq, target=args.target)
        if not res.get('success'):
            _fail(res)
        print(f"OK {ticket_id} finding F{seq} promoted -> {res['new_id']} "
              f"(new open bug, recorded — not worked right away)")

    # Field updates run before --note so a closure-guard denial leaves the
    # ticket's fields and notes untouched — the note used to be appended before
    # the guard could deny, stranding a partial write on a rejected operation
    # (SIMP-D2-071).
    if fields:
        result = update_ticket(ticket_id, target=args.target,
                               user_confirmed=args.user_confirmed, **fields)
        if not result.get('success'):
            cli_finish(result, ok="")
            return
        if result.get('retyped'):
            print(f"OK {ticket_id} re-typed {result['retyped']['from']} -> "
                  f"{result['retyped']['to']}")
        if result.get('warning'):
            print(f"WARN {result['warning']}")

    if args.note:
        note_result = append_note(ticket_id, args.note, target=args.target)
        if not note_result.get('success'):
            print(f"ERROR {note_result.get('error')}")
            sys.exit(1)

    # re-read so the printed ticket carries the note and the findings
    result = get_ticket(ticket_id, target=args.target)
    result['id'] = ticket_id
    cli_finish(result, ok=f"{ticket_id} updated")


if __name__ == '__main__':
    main()
