"""
Tool: ticket_merge.py
Purpose: CLI to fold one ticket into another without losing anything (SIMP-D2-155)

A ticket that turned out to be part of another ticket's work is merged into
it: its title, description and a digest of its notes become ONE finding on the
parent, its own findings move to the parent, and it becomes `merged` with a
pointer. Nothing is deleted — `ticket_read CHILD` still shows every word and
leads with `MERGED into PARENT (finding F<n>)`.

Usage:
    python src/utils/agent_skills/tickets/ticket_merge.py PROJ-014 --into PROJ-009 --dry-run
    python src/utils/agent_skills/tickets/ticket_merge.py PROJ-014 --into PROJ-009 \
        --reason "same chase stall, found while fixing 009"
    simplex ticket merge PROJ-014 --into PROJ-009
    python src/utils/agent_skills/tickets/ticket_merge.py PROJ-014 --undo     # its own ticket again

The finding's state follows the child's status: open / in_progress / blocked
-> open; pending_user_verification / done -> fixed; wont_fix -> wont_fix.

Not a way round the closure guard: an unconfirmed user-reported child makes
the parent need --user-confirmed, an unfinished user-facing child makes the
parent user-facing, and unfinished work cannot be folded into a done /
wont_fix parent. Refused: self-merge, different ticket DBs, a child already
merged, a parent that is itself merged, a loop, a child that is someone's epic.

--undo reverses a merge: the child gets back the status it had and the
findings the merge carried over; its merge finding stays on the other ticket,
marked `moved`. A priority or user-facing flag the merge gave the parent stays
(the output names it).

Output:
    OK PROJ-014 merged into PROJ-009 as finding F3 (open)
    { ... result JSON ... }
"""

import argparse
import json
import sys

from ticket_db import merge_ticket, unmerge_ticket


def main():
    parser = argparse.ArgumentParser(
        description='Fold a ticket into another: it becomes one finding on the parent')
    parser.add_argument('child', help='Ticket to fold in (it becomes `merged`)')
    parser.add_argument('--into', default=None, dest='parent',
                        help='Ticket that takes it over, in the same ticket DB')
    parser.add_argument('--undo', action='store_true',
                        help='Reverse an earlier merge of this ticket: it is its own ticket '
                             'again, with the status and findings it had')
    parser.add_argument('--reason', default=None,
                        help='Why they are one piece of work (noted on both tickets)')
    parser.add_argument('--dry-run', action='store_true', dest='dry_run',
                        help='Print what would happen and change nothing')
    parser.add_argument('--target', default=None,
                        help='Target project (routes to that project\'s ticket DB). '
                             'When omitted, inferred from ticket ID prefix.')
    args = parser.parse_args()

    if bool(args.parent) == bool(args.undo):
        print("ERROR give exactly one of --into PARENT (merge) or --undo (reverse a merge)")
        sys.exit(1)
    if args.undo:
        result = unmerge_ticket(args.child, reason=args.reason, dry_run=args.dry_run,
                                target=args.target)
        if not result.get('success'):
            print(f"ERROR {result.get('error', 'Unknown error')}")
            sys.exit(1)
        child, holder = result['child'], result['holder']
        print(f"{'DRY RUN — would un-merge' if args.dry_run else 'OK un-merged'} {child} from "
              f"{holder} (finding F{result['finding']}): status back to "
              f"{result['restored_status']}")
        for m in result['returned_findings']:
            print(f"  finding {holder} F{m['from']} -> {child} F{m['to']}")
        for line in result['kept'] + result.get('cleared', []):
            print(f"  NOTE {line}")
        if args.dry_run:
            print("Nothing was changed.")
        else:
            print(json.dumps(result, indent=2, default=str))
        return

    result = merge_ticket(args.child, args.parent, reason=args.reason, dry_run=args.dry_run,
                          target=args.target)
    if not result.get('success'):
        print(f"ERROR {result.get('error', 'Unknown error')}")
        sys.exit(1)

    child, parent = result['child'], result['parent']
    verb = "DRY RUN — would merge" if args.dry_run else "OK"
    tail = (f"{child} into {parent} as finding F{result['finding']} ({result['finding_state']})"
            if args.dry_run else
            f"{child} merged into {parent} as finding F{result['finding']} "
            f"({result['finding_state']})")
    print(f"{verb} {tail}")
    print(f"  {child} was {result['child_was']}; it becomes merged and keeps its text")
    for m in result['moved_findings']:
        print(f"  finding {child} F{m['from']} -> {parent} F{m['to']}")
    for line in result['inherits']:
        print(f"  NOTE {line}")
    if args.dry_run:
        print("Nothing was changed.")
    else:
        print(json.dumps(result, indent=2, default=str))


if __name__ == '__main__':
    main()
