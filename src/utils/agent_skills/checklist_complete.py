"""
Tool: Checklist Complete (SIMP-D2-080)
Purpose: Close a review round the way animal-town does, mechanically:
         (1) the user's annotated twin `<name>_reviewed.md` must exist;
         (2) a block is appended to that day's `00-REVIEW_SUMMARY.md` (result +
             tickets created, titles pulled from the ticket DB) — a user-facing
             digest only, never read back as state;
         (3) both files move into `testing/<date>/completed/` (git mv when the
             file is tracked, plain move otherwise), so the top level of a day
             folder is always what still needs testing plus the summary.

Ticket creation from the annotations happens BEFORE this tool runs (order is
fixed: tickets first, then summary, then move) — pass their ids in --tickets.

Usage:
    checklist_complete.py <checklist-path> --result "<one line>" [--tickets ID ...]
    simplex checklist complete <checklist-path> --result "..." [--tickets ID ...]
"""

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from .tickets import ticket_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "tickets"))
    import ticket_db

SUMMARY_NAME = '00-REVIEW_SUMMARY.md'
COMPLETED = 'completed'


def _tracked(path: Path) -> bool:
    try:
        res = subprocess.run(['git', '-C', str(path.parent), 'ls-files', '--error-unmatch', path.name],
                             capture_output=True, text=True, timeout=10)
        return res.returncode == 0
    except Exception:
        return False


def _move(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if _tracked(src):
        res = subprocess.run(['git', '-C', str(src.parent), 'mv', src.name, str(dst)],
                             capture_output=True, text=True, timeout=10)
        if res.returncode == 0:
            return
    shutil.move(str(src), str(dst))


def summary_block(checklist: Path, result: str, tickets: list) -> str:
    lines = [f"## {checklist.name} — {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
             f"**Result:** {result.strip()}", "", "**Tickets:**"]
    if tickets:
        for tid in tickets:
            got = ticket_db.get_ticket(tid.upper())
            title = got['ticket']['title'] if got.get('success') else '(not found in any ticket DB)'
            lines.append(f"- {tid.upper()} — {title}")
    else:
        lines.append("- (none)")
    lines.append("")
    return "\n".join(lines) + "\n"


def complete(checklist: Path, result: str, tickets: list) -> dict:
    checklist = checklist.resolve()
    if not checklist.is_file() or not checklist.name.endswith('-manual-tests.md'):
        return {"success": False, "error": f"not a checklist: {checklist}"}
    if COMPLETED in checklist.parts:
        return {"success": False, "error": f"already completed: {checklist}"}
    reviewed = checklist.with_name(checklist.name[:-3] + '_reviewed.md')
    if not reviewed.is_file():
        return {"success": False, "error": (
            f"no reviewed twin: {reviewed.name} — the user returns the annotated copy under that "
            f"name; a round is not complete without it")}
    day_dir = checklist.parent
    summary = day_dir / SUMMARY_NAME
    header = "" if summary.exists() else f"# Review summary — {day_dir.name}\n\nUser-facing digest of returned checklists. Not state: the queue lives in the ticket DB.\n\n"
    with summary.open('a', encoding='utf-8') as f:
        f.write(header + summary_block(checklist, result, tickets))
    dest_dir = day_dir / COMPLETED
    moved = []
    for src in (checklist, reviewed):
        dst = dest_dir / src.name
        _move(src, dst)
        moved.append(dst.as_posix())
    return {"success": True, "summary": summary.as_posix(), "moved": moved}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Complete a review round: summary entry + move to completed/")
    ap.add_argument('checklist', help="Path of the original checklist (not the _reviewed twin)")
    ap.add_argument('--result', required=True, help="One-line outcome for the day's summary")
    ap.add_argument('--tickets', nargs='*', default=[], help="Ticket IDs created from the annotations")
    args = ap.parse_args(argv)
    res = complete(Path(args.checklist), args.result, args.tickets)
    if not res.get('success'):
        print(f"ERROR {res['error']}")
        return 1
    print(f"OK summary updated: {res['summary']}")
    for m in res['moved']:
        print(f"   moved -> {m}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
