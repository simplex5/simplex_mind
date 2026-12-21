"""
Tool: ticket_read.py
Purpose: CLI to read a single ticket in full detail

Usage:
    python src/utils/agent_skills/tickets/ticket_read.py --id PROJ-001
    python src/utils/agent_skills/tickets/ticket_read.py --id PROJ-122
    python src/utils/agent_skills/tickets/ticket_read.py --id PROJ-122 --target other-project

Output:
    Formatted ticket detail block + JSON. A merged ticket leads with
    `MERGED into <parent> (finding F<n>)`; a ticket with findings prints a
    Findings section (number, state, who found it, text) and the JSON carries
    them whole under "findings" (SIMP-D2-155).
"""

import argparse
import json
import sys

from ticket_db import get_ticket

FINDING_CLIP = 400  # the block stays readable; the JSON below it carries the full text


def format_findings(findings: list) -> list:
    """Findings section lines: `  F2  fixed  [reviewer]  text — note`."""
    if not findings:
        return []
    n_open = sum(1 for f in findings if f.get('state') == 'open')
    lines = ['', f"Findings ({n_open} open / {len(findings)}):"]
    width = max(len(f.get('state') or '') for f in findings)
    for f in findings:
        text = ' '.join((f.get('text') or '').split())
        if len(text) > FINDING_CLIP:
            text = f"{text[:FINDING_CLIP]}… (+{len(text) - FINDING_CLIP} chars in the JSON)"
        tags = []
        if f.get('found_by'):
            tags.append(f"[{f['found_by']}]")
        if f.get('merged_ticket'):
            tags.append(f"[was {f.get('merged_status')}]")
        if f.get('moved_from'):
            tags.append(f"[from {f['moved_from']}]")
        if f.get('moved_to'):
            tags.append(f"-> {f['moved_to']}")
        line = f"  F{f.get('seq')}  {(f.get('state') or '').ljust(width)}  {' '.join(tags + [text])}"
        if f.get('resolution_note'):
            line += f" — {f['resolution_note']}"
        lines.append(line)
    return lines


def format_ticket(t: dict) -> str:
    lines = []
    if t.get('status') == 'merged':
        # The pointer is the first line: everything below is history, the work is elsewhere.
        # A parent merged onward took the finding with it — then the line names where it is now.
        where = t.get('merged_finding') or {}
        at = ''
        if where.get('seq'):
            at = f" (finding F{where['seq']}"
            at += ")" if where.get('ticket_id') == t.get('merged_into') else f" on {where.get('ticket_id')})"
        lines.append(f"MERGED into {t.get('merged_into')}{at}")
    lines += [
        f"{'='*60}",
        f"  {t.get('id')}  [{t.get('ticket_type','').upper()}]  {t.get('status','').upper()}  priority:{t.get('priority','')}",
        f"{'='*60}",
        f"Title:    {t.get('title','')}",
        f"Project:  {t.get('project','')}",
        f"Created:  {t.get('created_at','')}",
        f"Updated:  {t.get('updated_at','')}",
    ]
    if t.get('resolved_at'):
        lines.append(f"Resolved: {t.get('resolved_at')}")
    if t.get('subject'):
        lines.append(f"Subject:  {t.get('subject')}")
    if t.get('epic'):
        lines.append(f"Epic:     {t.get('epic')}")
    # Size track of delegated work (SIMP-D1-200). An unsized ticket that can
    # still be worked says so; a closed one without a size stays quiet.
    if t.get('size'):
        lines.append(f"Size:     {t.get('size')}")
    elif t.get('status') not in ('done', 'wont_fix', 'merged'):
        lines.append("Size:     not set")
    # Fast mark (SIMP-D1-208): code built fast, never checked since this commit.
    if t.get('fast_base'):
        lines.append(f"Fast:     unchecked since {t.get('fast_base')}")
    if t.get('epic_of'):
        counts = ', '.join(f"{n} {status}" for status, n in sorted(t['epic_of'].items()))
        lines.append(f"Epic of:  {sum(t['epic_of'].values())} ticket(s) — {counts}")
    if t.get('split_from'):
        lines.append(f"Split from: {t.get('split_from')}")
    if t.get('user_facing'):
        lines.append("User-facing: yes — closes only on the user's checklist marks (SIMP-D2-080)")
    if t.get('checklist'):
        lines.append(f"Checklist: {t.get('checklist')}")
    if t.get('carries_user_reports'):
        lines.append(f"Carries user report(s): {', '.join(t['carries_user_reports'])} — "
                     f"closing needs the user's confirmation (SIMP-D2-155)")
    lines.append('')
    lines.append('Description:')
    lines.append(t.get('description', '(none)') or '(none)')
    lines.append('')
    lines.append('How discovered:')
    lines.append(t.get('how_discovered', '') or '(not specified)')
    lines.extend(format_findings(t.get('findings') or []))
    notes = t.get('notes', '')
    if notes:
        lines.append('')
        lines.append('Notes:')
        lines.append(notes)
    lines.append(f"{'='*60}")
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='Read a single ticket')
    parser.add_argument('--id', required=True, help='Ticket ID (e.g. PROJ-001)')
    parser.add_argument('--target', default=None,
                        help='Target project (routes to that project\'s ticket DB). '
                             'When omitted, inferred from ticket ID prefix.')

    args = parser.parse_args()
    ticket_id = args.id.upper()

    result = get_ticket(ticket_id, target=args.target)

    if not result.get('success'):
        print(f"ERROR {result.get('error')}")
        sys.exit(1)

    print(format_ticket(result['ticket']))
    print()
    print(json.dumps(result, indent=2, default=str))


if __name__ == '__main__':
    main()
